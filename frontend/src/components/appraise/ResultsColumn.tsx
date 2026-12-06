import { useEffect, useState } from "react";
import { getCollectionRepository } from "../../repositories/collectionRepository";
import { BatchCardOption, ScanResult } from "../../types/app";
import { formatCurrency } from "../../utils/format";
import { CardCorrectionSearch } from "./CardCorrectionSearch";
import { EmptyReport } from "./EmptyReport";

type ResultsColumnProps = {
  authToken: string | null;
  hasBackToSearchPage?: boolean;
  onCollectionAdded?: () => void;
  onBackToSearchPage?: () => void;
  onSearchPageClick?: () => void;
  onClose?: () => void;
  reportPreviewUrl: string | null;
  result: ScanResult | null;
};

const collectionRepository = getCollectionRepository();

export function ResultsColumn({
  authToken,
  hasBackToSearchPage,
  onBackToSearchPage,
  onCollectionAdded,
  onClose,
  reportPreviewUrl,
  result,
}: ResultsColumnProps) {
  const [collectionStatus, setCollectionStatus] = useState<
    "idle" | "loading" | "success" | "error"
  >("idle");
  const [correction, setCorrection] = useState<BatchCardOption | null>(null);

  useEffect(() => {
    setCorrection(null);
    setCollectionStatus("idle");
  }, [result]);

  const shownName = correction?.name ?? result?.card.name ?? "";
  const shownSet = correction?.set_name ?? result?.set_name ?? "Pending";
  const shownNumber = correction?.number ?? result?.card.card_number ?? "Pending";
  const shownLanguage = correction?.language ?? result?.card.language ?? "Pending";
  const shownPrice = correction?.pricing ?? result?.pricing ?? 0;

  async function handleAddToCollection() {
    setCollectionStatus("loading");

    try {
      await collectionRepository.addScanToCollection(authToken!, {
        name: shownName,
        set: shownSet === "Pending" ? "Unknown Set" : shownSet,
        number: shownNumber === "Pending" ? "--" : shownNumber,
        price: shownPrice,
        image: correction?.image_url || result!.image_url || reportPreviewUrl,
        language: correction?.language ?? result!.card.language,
        pricing_catalog_id: correction ? null : result!.pricing_catalog_id,
      });

      setCollectionStatus("success");
      onCollectionAdded?.();
    } catch (caughtError) {
      console.error(caughtError);
      setCollectionStatus("error");
    }
  }

  const artSrc = correction?.image_url || result?.image_url || reportPreviewUrl;

  return (
    <article className="panel report-modal__panel results-column">
      {result ? (
        <>
          <div className="appraisal-header">
            {onClose ? (
              <button className="report-modal__close" onClick={onClose} type="button">
                Close
              </button>
            ) : null}
          </div>
          <div className="appraisal-art">
            {artSrc ? (
              <img alt={shownName} src={artSrc} />
            ) : (
              <div className="appraisal-art__placeholder">Card Art</div>
            )}
          </div>
          <div className="appraisal-details">
            <h2 className="appraisal-name">{shownName}</h2>
            <div className="appraisal-separator" />
            <dl className="appraisal-meta">
              <div className="appraisal-meta__row">
                <dt>Set</dt>
                <dd>{shownSet}</dd>
              </div>
              <div className="appraisal-meta__row">
                <dt>Number</dt>
                <dd>{shownNumber ?? "Pending"}</dd>
              </div>
              <div className="appraisal-meta__row">
                <dt>Language</dt>
                <dd>{shownLanguage ?? "Pending"}</dd>
              </div>
            </dl>
            <div className="appraisal-price">
              <span className="appraisal-price__label">Price</span>
              <strong className="appraisal-price__value">{formatCurrency("USD", shownPrice)}</strong>
            </div>
            <CardCorrectionSearch
              authToken={authToken}
              onSelect={(option) => {
                setCorrection(option);
                setCollectionStatus("idle");
              }}
            />
            <div className="appraisal-actions">
              <div className="appraisal-actions__buttons">
                {hasBackToSearchPage ? (
                  <button className="secondary-button appraisal-cta" onClick={onBackToSearchPage} type="button">
                    Back
                  </button>
                ) : null}
                <button
                  className="primary-button appraisal-cta"
                  disabled={collectionStatus === "loading" || !authToken}
                  onClick={handleAddToCollection}
                  type="button"
                >
                  {collectionStatus === "loading" ? "Adding..." : "Add to collection"}
                </button>
              </div>
              {collectionStatus === "success" ? (
                <span className="report-actions__status report-actions__status--success">
                  Saved to collection.
                </span>
              ) : null}
              {collectionStatus === "error" ? (
                <span className="report-actions__status report-actions__status--error">
                  Could not save to collection.
                </span>
              ) : null}
            </div>
          </div>
        </>
      ) : (
        <EmptyReport />
      )}
    </article>
  );
}
