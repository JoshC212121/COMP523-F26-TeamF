import { PointerEvent, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CardCorrectionSearch } from "./CardCorrectionSearch";
import { getCollectionRepository } from "../../repositories/collectionRepository";
import { identifyCrop } from "../../repositories/scanRepository";
import { BatchCardOption, BatchDetectedCard, BatchScanResult } from "../../types/app";
import { cropImageBlob } from "../../utils/cropImage";
import { formatCurrency } from "../../utils/format";

type BatchScanPanelProps = {
  authToken: string | null;
  onClose: () => void;
  onCollectionAdded?: () => void;
  previewUrl: string | null;
  result: BatchScanResult;
};

const collectionRepository = getCollectionRepository();

function optionFromDetected(card: BatchDetectedCard): BatchCardOption {
  return {
    id: card.scrydex_id || `crop-${card.index}`,
    name: card.card.name,
    number: card.card.card_number,
    set_name: card.set_name ?? "Unknown Set",
    pricing: card.pricing,
    image_url: card.image_url ?? "",
    language: card.card.language,
  };
}

function isNamed(name: string) {
  const normalized = name.trim().toLowerCase();
  return normalized !== "" && normalized !== "unknown" && normalized !== "unknown card";
}

function choiceFor(card: BatchDetectedCard, selectedId?: string): BatchCardOption | undefined {
  const matches = card.matches ?? [];
  if (matches.length === 0) {
    return undefined;
  }
  const id = selectedId ?? card.scrydex_id ?? matches[0]?.id;
  return matches.find((match) => match.id === id) ?? matches[0];
}

function resolvedCard(card: BatchDetectedCard, choice?: BatchCardOption) {
  return {
    name: choice?.name ?? card.card.name,
    set: choice?.set_name ?? card.set_name ?? "Unknown Set",
    number: choice?.number ?? card.card.card_number ?? "",
    price: choice?.pricing ?? card.pricing,
    image: choice?.image_url ?? card.image_url,
    language: choice?.language ?? card.card.language,
  };
}

export function BatchScanPanel({
  authToken,
  onClose,
  onCollectionAdded,
  previewUrl,
  result,
}: BatchScanPanelProps) {
  const [selectedIds, setSelectedIds] = useState<Record<number, string>>({});
  const [corrections, setCorrections] = useState<Record<number, BatchCardOption>>({});
  const [boxes, setBoxes] = useState<Record<number, number[]>>({});
  const [addedCards, setAddedCards] = useState<BatchDetectedCard[]>([]);
  const [draftBox, setDraftBox] = useState<number[] | null>(null);
  const [checkingIndex, setCheckingIndex] = useState<number | null>(null);
  const [cropNotes, setCropNotes] = useState<Record<number, string>>({});
  const [included, setIncluded] = useState<Record<number, boolean>>({});
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedCount, setSavedCount] = useState<number | null>(null);
  const [printingIndex, setPrintingIndex] = useState<number | null>(null);
  const photoRef = useRef<HTMLDivElement | null>(null);
  const nextIndexRef = useRef(0);
  const dragRef = useRef<{
    index: number;
    pointerId: number;
    originX: number;
    originY: number;
    box: number[];
    latest: number[];
    mode: "move" | "resize";
  } | null>(null);
  const drawRef = useRef<{
    pointerId: number;
    originX: number;
    originY: number;
    latest: number[];
  } | null>(null);

  useEffect(() => {
    setAddedCards([]);
    setPrintingIndex(null);
    nextIndexRef.current = result.cards.reduce((max, card) => Math.max(max, card.index), -1) + 1;
  }, [result]);

  const cards = [...result.cards, ...addedCards];

  function boxFor(card: BatchDetectedCard) {
    return boxes[card.index] ?? card.box;
  }

  function boxStyle(box: number[]) {
    const [x1 = 0, y1 = 0, x2 = 0, y2 = 0] = box;
    return {
      left: `${(x1 / result.image_width) * 100}%`,
      top: `${(y1 / result.image_height) * 100}%`,
      width: `${((x2 - x1) / result.image_width) * 100}%`,
      height: `${((y2 - y1) / result.image_height) * 100}%`,
    };
  }

  function choiceForCard(card: BatchDetectedCard) {
    return corrections[card.index] ?? choiceFor(card, selectedIds[card.index]);
  }

  function choosePrinting(index: number, optionId: string) {
    setCorrections((current) => {
      const next = { ...current };
      delete next[index];
      return next;
    });
    setSelectedIds((current) => ({ ...current, [index]: optionId }));
    setPrintingIndex(null);
  }

  function cardIncluded(card: BatchDetectedCard) {
    if (card.index in included) {
      return included[card.index];
    }
    return isNamed(resolvedCard(card, choiceForCard(card)).name);
  }

  function imagePoint(event: PointerEvent<HTMLElement>) {
    const rect = photoRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) {
      return [0, 0];
    }
    return [
      ((event.clientX - rect.left) / rect.width) * result.image_width,
      ((event.clientY - rect.top) / rect.height) * result.image_height,
    ];
  }

  function startDrag(
    event: PointerEvent<HTMLElement>,
    card: BatchDetectedCard,
    mode: "move" | "resize",
    captureTarget: HTMLElement,
  ) {
    event.preventDefault();
    event.stopPropagation();
    captureTarget.setPointerCapture(event.pointerId);
    const [x, y] = imagePoint(event);
    const box = boxFor(card);
    dragRef.current = {
      index: card.index,
      pointerId: event.pointerId,
      originX: x,
      originY: y,
      box: [...box],
      latest: [...box],
      mode,
    };
  }

  function moveDrag(event: PointerEvent<HTMLElement>) {
    const drag = dragRef.current;
    if (!drag || event.pointerId !== drag.pointerId) {
      return;
    }
    const [x, y] = imagePoint(event);
    const [x1, y1, x2, y2] = drag.box;
    let next: number[];
    if (drag.mode === "resize") {
      const nextX2 = Math.max(x1 + 40, Math.min(result.image_width, x2 + (x - drag.originX)));
      const nextY2 = Math.max(y1 + 40, Math.min(result.image_height, y2 + (y - drag.originY)));
      next = [x1, y1, nextX2, nextY2];
    } else {
      const width = x2 - x1;
      const height = y2 - y1;
      const nextX1 = Math.max(0, Math.min(result.image_width - width, x1 + (x - drag.originX)));
      const nextY1 = Math.max(0, Math.min(result.image_height - height, y1 + (y - drag.originY)));
      next = [nextX1, nextY1, nextX1 + width, nextY1 + height];
    }
    drag.latest = next;
    setBoxes((current) => ({ ...current, [drag.index]: next }));
  }

  async function finishDrag(event: PointerEvent<HTMLElement>) {
    const drag = dragRef.current;
    if (!drag || event.pointerId !== drag.pointerId) {
      return;
    }
    dragRef.current = null;
    const [x1, y1, x2, y2] = drag.box;
    const [nx1, ny1, nx2, ny2] = drag.latest;
    const moved = Math.abs(nx1 - x1) + Math.abs(ny1 - y1) + Math.abs(nx2 - x2) + Math.abs(ny2 - y2);
    if (moved < 4) {
      return;
    }
    await identifyBox(drag.index, drag.latest);
  }

  function startDraw(event: PointerEvent<HTMLDivElement>) {
    if (dragRef.current || drawRef.current) {
      return;
    }
    if ((event.target as HTMLElement).closest(".batch-photo__box")) {
      return;
    }
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    const [x, y] = imagePoint(event);
    const box = [
      Math.max(0, Math.min(result.image_width, x)),
      Math.max(0, Math.min(result.image_height, y)),
      Math.max(0, Math.min(result.image_width, x)),
      Math.max(0, Math.min(result.image_height, y)),
    ];
    drawRef.current = { pointerId: event.pointerId, originX: box[0], originY: box[1], latest: box };
    setDraftBox(box);
  }

  function moveDraw(event: PointerEvent<HTMLDivElement>) {
    const draw = drawRef.current;
    if (!draw || event.pointerId !== draw.pointerId) {
      return;
    }
    const [x, y] = imagePoint(event);
    const x1 = Math.max(0, Math.min(draw.originX, x));
    const y1 = Math.max(0, Math.min(draw.originY, y));
    const x2 = Math.min(result.image_width, Math.max(draw.originX, x));
    const y2 = Math.min(result.image_height, Math.max(draw.originY, y));
    draw.latest = [x1, y1, x2, y2];
    setDraftBox(draw.latest);
  }

  async function finishDraw(event: PointerEvent<HTMLDivElement>) {
    const draw = drawRef.current;
    if (!draw || event.pointerId !== draw.pointerId) {
      return;
    }
    drawRef.current = null;
    const box = draw.latest;
    setDraftBox(null);
    if (box[2] - box[0] < 40 || box[3] - box[1] < 40) {
      return;
    }
    const index = nextIndexRef.current;
    nextIndexRef.current += 1;
    setAddedCards((current) => [
      ...current,
      { index, box, card: { name: "Unknown" }, pricing: 0 },
    ]);
    await identifyBox(index, box);
  }

  function applyCorrection(index: number, option: BatchCardOption) {
    setCorrections((current) => ({ ...current, [index]: option }));
    setSelectedIds((current) => ({ ...current, [index]: option.id }));
    setIncluded((current) => ({ ...current, [index]: isNamed(option.name) }));
  }

  async function identifyBox(index: number, box: number[]) {
    if (!previewUrl || !authToken) {
      return;
    }
    setCheckingIndex(index);
    setCropNotes((current) => ({ ...current, [index]: "" }));
    try {
      const blob = await cropImageBlob(previewUrl, box, result.image_width, result.image_height);
      const identified = await identifyCrop(authToken, blob);
      applyCorrection(index, optionFromDetected(identified));
    } catch (caught) {
      setCropNotes((current) => ({
        ...current,
        [index]: caught instanceof Error ? caught.message : "Could not identify that crop.",
      }));
    } finally {
      setCheckingIndex(null);
    }
  }

  const selectedCount = cards.filter(cardIncluded).length;

  async function addSelected() {
    setSaving(true);
    setSaveError(null);
    setSavedCount(null);
    try {
      const chosen = cards.filter(cardIncluded);
      for (const card of chosen) {
        const resolved = resolvedCard(card, choiceForCard(card));
        await collectionRepository.addScanToCollection(authToken, {
          name: resolved.name,
          set: resolved.set,
          number: resolved.number,
          price: resolved.price,
          image: resolved.image,
          language: resolved.language,
        });
      }
      setSavedCount(chosen.length);
      onCollectionAdded?.();
    } catch (caught) {
      setSaveError(
        caught instanceof Error ? caught.message : "Could not add those cards.",
      );
    } finally {
      setSaving(false);
    }
  }

  const printingCard = printingIndex === null ? null : cards.find((card) => card.index === printingIndex) ?? null;
  const printingMatches = printingCard?.matches ?? [];
  const printingChoice = printingCard ? choiceForCard(printingCard) : undefined;

  return (
    <>
    <div
      aria-modal="true"
      className="report-modal"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
      role="dialog"
    >
      <article
        className="panel report-panel report-modal__panel"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="report-panel__header">
          <div>
            <p className="panel__eyebrow">Batch scan</p>
            <h2>
              {cards.length} card{cards.length === 1 ? "" : "s"}
            </h2>
          </div>
          <button className="report-modal__close" onClick={onClose} type="button">
            Close
          </button>
        </div>

        {result.warnings?.map((warning) => (
          <p className="batch-card__warning" key={warning}>
            {warning}
          </p>
        ))}

        {previewUrl ? (
          <div className="batch-photo">
            <p className="batch-photo__hint">
              Drag on the photo to draw a box around a missed card. Drag a box to move it. The corner changes its size.
            </p>
            <div
              className="batch-photo__frame"
              onPointerCancel={(event) => void finishDraw(event)}
              onPointerDown={startDraw}
              onPointerMove={moveDraw}
              onPointerUp={(event) => void finishDraw(event)}
              ref={photoRef}
            >
            <img alt="Scanned cards" draggable={false} src={previewUrl} />
            {draftBox ? (
              <div className="batch-photo__box batch-photo__box--draft" style={boxStyle(draftBox)} />
            ) : null}
            {cards.map((card) => {
              return (
                <div
                  className="batch-photo__box"
                  key={card.index}
                  onPointerDown={(event) => startDrag(event, card, "move", event.currentTarget)}
                  onPointerMove={moveDrag}
                  onPointerUp={(event) => void finishDrag(event)}
                  style={boxStyle(boxFor(card))}
                >
                  <span>{card.index + 1}</span>
                  <button
                    aria-label={`Resize card ${card.index + 1}`}
                    className="batch-photo__handle"
                    onPointerDown={(event) =>
                      startDrag(event, card, "resize", event.currentTarget.parentElement as HTMLElement)
                    }
                    type="button"
                  />
                </div>
              );
            })}
            </div>
          </div>
        ) : null}

        <ul className="batch-card-list">
          {cards.map((card) => {
            const choice = choiceForCard(card);
            const resolved = resolvedCard(card, choice);
            const matches = card.matches ?? [];
            return (
              <li className="batch-card" key={card.index}>
                {resolved.image ? (
                  <img alt="" src={resolved.image} />
                ) : (
                  <div className="batch-card__placeholder" />
                )}
                <div>
                  <label className="batch-card__include">
                    <input
                      checked={cardIncluded(card)}
                      onChange={(event) =>
                        setIncluded((current) => ({
                          ...current,
                          [card.index]: event.target.checked,
                        }))
                      }
                      type="checkbox"
                    />
                    <strong>
                      {card.index + 1}. {resolved.name}
                    </strong>
                  </label>
                  <p>
                    {resolved.set}
                    {resolved.number ? ` · #${resolved.number}` : ""}
                    {resolved.language ? ` · ${resolved.language}` : ""}
                  </p>
                  <p>{formatCurrency("USD", resolved.price)}</p>
                  {matches.length > 1 ? (
                    <button
                      className="secondary-button"
                      onClick={() => setPrintingIndex(card.index)}
                      type="button"
                    >
                      Alternate printings
                    </button>
                  ) : null}
                  {checkingIndex === card.index ? <p>Checking this crop...</p> : null}
                  {cropNotes[card.index] ? (
                    <p className="batch-card__warning">{cropNotes[card.index]}</p>
                  ) : null}
                  {!corrections[card.index] && card.warning ? (
                    <p className="batch-card__warning">{card.warning}</p>
                  ) : null}
                  <CardCorrectionSearch
                    authToken={authToken}
                    onSelect={(option) => applyCorrection(card.index, option)}
                  />
                </div>
              </li>
            );
          })}
        </ul>

        {saveError ? <p className="batch-card__warning">{saveError}</p> : null}
        {savedCount !== null ? (
          <p>
            Added {savedCount} card{savedCount === 1 ? "" : "s"} to your collection.
          </p>
        ) : null}

        <button
          className="primary-button"
          disabled={saving || selectedCount === 0}
          onClick={() => void addSelected()}
          type="button"
        >
          {saving ? "Adding..." : `Add selected (${selectedCount})`}
        </button>
      </article>
    </div>
    {printingCard
      ? createPortal(
          <div
            aria-label="Alternate printings"
            aria-modal="true"
            className="batch-printings-modal"
            onClick={() => setPrintingIndex(null)}
            role="dialog"
          >
            <article
              className="batch-printings-modal__panel"
              onClick={(event) => event.stopPropagation()}
            >
              <div className="batch-printings-modal__header">
                <div>
                  <p className="panel__eyebrow">Alternate printings</p>
                  <h2>{printingCard.card.name}</h2>
                </div>
                <button
                  className="report-modal__close"
                  onClick={() => setPrintingIndex(null)}
                  type="button"
                >
                  Close
                </button>
              </div>
              <ul className="batch-printings-modal__grid">
                {printingMatches.map((match) => (
                  <li key={match.id}>
                    <button
                      aria-pressed={printingChoice?.id === match.id}
                      onClick={() => choosePrinting(printingCard.index, match.id)}
                      type="button"
                    >
                      {match.image_url ? (
                        <img alt={`${match.name}, ${match.set_name}`} src={match.image_url} />
                      ) : (
                        <span className="batch-printings-modal__placeholder" />
                      )}
                      <span>
                        <strong>{match.name}</strong>
                        <br />
                        {match.set_name} · #{match.number ?? "?"}
                        {match.language ? ` · ${match.language}` : ""}
                        <br />
                        {formatCurrency("USD", match.pricing)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </article>
          </div>,
          document.body,
        )
      : null}
    </>
  );
}
