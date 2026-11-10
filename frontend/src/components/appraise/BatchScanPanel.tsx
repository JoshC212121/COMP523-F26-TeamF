import { useState } from "react";
import { getCollectionRepository } from "../../repositories/collectionRepository";
import { BatchCardOption, BatchDetectedCard, BatchScanResult } from "../../types/app";
import { formatCurrency } from "../../utils/format";

type BatchScanPanelProps = {
  authToken: string | null;
  onClose: () => void;
  onCollectionAdded?: () => void;
  previewUrl: string | null;
  result: BatchScanResult;
};

const collectionRepository = getCollectionRepository();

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
  const [included, setIncluded] = useState<Record<number, boolean>>({});
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [savedCount, setSavedCount] = useState<number | null>(null);

  function cardIncluded(card: BatchDetectedCard) {
    if (card.index in included) {
      return included[card.index];
    }
    return isNamed(resolvedCard(card, choiceFor(card, selectedIds[card.index])).name);
  }

  const selectedCount = result.cards.filter(cardIncluded).length;

  async function addSelected() {
    setSaving(true);
    setSaveError(null);
    setSavedCount(null);
    try {
      const chosen = result.cards.filter(cardIncluded);
      for (const card of chosen) {
        const resolved = resolvedCard(card, choiceFor(card, selectedIds[card.index]));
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

  return (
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
              {result.cards.length} card{result.cards.length === 1 ? "" : "s"}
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
            <img alt="Scanned cards" src={previewUrl} />
            {result.cards.map((card) => {
              const [x1 = 0, y1 = 0, x2 = 0, y2 = 0] = card.box;
              return (
                <div
                  className="batch-photo__box"
                  key={card.index}
                  style={{
                    left: `${(x1 / result.image_width) * 100}%`,
                    top: `${(y1 / result.image_height) * 100}%`,
                    width: `${((x2 - x1) / result.image_width) * 100}%`,
                    height: `${((y2 - y1) / result.image_height) * 100}%`,
                  }}
                >
                  <span>{card.index + 1}</span>
                </div>
              );
            })}
          </div>
        ) : null}

        <ul className="batch-card-list">
          {result.cards.map((card) => {
            const choice = choiceFor(card, selectedIds[card.index]);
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
                    <label>
                      Printing
                      <select
                        onChange={(event) =>
                          setSelectedIds((current) => ({
                            ...current,
                            [card.index]: event.target.value,
                          }))
                        }
                        value={choice?.id ?? ""}
                      >
                        {matches.map((match) => (
                          <option key={match.id} value={match.id}>
                            {match.set_name} · #{match.number ?? "?"} ·{" "}
                            {formatCurrency("USD", match.pricing)}
                          </option>
                        ))}
                      </select>
                    </label>
                  ) : null}
                  {card.warning ? <p className="batch-card__warning">{card.warning}</p> : null}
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
  );
}
