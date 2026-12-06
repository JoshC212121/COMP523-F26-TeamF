import { useEffect, useMemo, useRef, useState } from "react";
import { ScreenHeader } from "../components/common/ScreenHeader";
import { CollectionGrid } from "../components/collection/CollectionGrid";
import { CollectionList } from "../components/collection/CollectionList";
import { CollectionStats } from "../components/collection/CollectionStats";
import { CollectionSearch } from "../components/collection/CollectionSearch";
import { CollectionSelectionPanel } from "../components/appraise/CollectionSelectionPanel";
import { useCollectionAccents } from "../hooks/useCollectionAccents";
import { CollectionCard } from "../types/app";

type CollectionSort =
  | "name"
  | "set"
  | "price-desc"
  | "price-asc"
  | "copies-desc"
  | "copies-asc";

const COLLECTION_PAGE_SIZE = 10;

type CollectionLayout = "grid" | "list";

type CollectionScreenProps = {
  cards: CollectionCard[];
  authToken?: string | null;
  onCardQuantityChange: (cardId: string, nextQuantity: number) => void;
  onRemoveCard: (cardId: string) => void;
};

export function CollectionScreen({
  cards,
  authToken = null,
  onCardQuantityChange,
  onRemoveCard,
}: CollectionScreenProps) {
  const [activeCardId, setActiveCardId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState<CollectionSort>("name");
  const [layout, setLayout] = useState<CollectionLayout>("grid");
  const [visibleCount, setVisibleCount] = useState(COLLECTION_PAGE_SIZE);
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  const activeCard = useMemo(
    () => cards.find((card) => card.id === activeCardId) ?? null,
    [activeCardId, cards],
  );
  const normalizedQuery = search.trim().toLowerCase();
  const filteredCards = useMemo(() => {
    if (!normalizedQuery) {
      return cards;
    }

    return cards.filter((card) => {
      return (
        card.name.toLowerCase().includes(normalizedQuery) ||
        card.set.toLowerCase().includes(normalizedQuery) ||
        card.number.toLowerCase().includes(normalizedQuery)
      );
    });
  }, [cards, normalizedQuery]);

  const sortedCards = useMemo(() => {
    const cardsToSort = [...filteredCards];

    if (sortBy === "price-desc") {
      return cardsToSort.sort((left, right) => right.price - left.price);
    }

    if (sortBy === "price-asc") {
      return cardsToSort.sort((left, right) => left.price - right.price);
    }

    if (sortBy === "copies-desc") {
      return cardsToSort.sort((left, right) => right.quantity - left.quantity);
    }

    if (sortBy === "copies-asc") {
      return cardsToSort.sort((left, right) => left.quantity - right.quantity);
    }

    if (sortBy === "set") {
      return cardsToSort.sort((left, right) => {
        return (
          left.set.localeCompare(right.set) ||
          left.name.localeCompare(right.name) ||
          left.number.localeCompare(right.number)
        );
      });
    }

    return cardsToSort.sort((left, right) => {
      return (
        left.name.localeCompare(right.name) ||
        left.set.localeCompare(right.set) ||
        left.number.localeCompare(right.number)
      );
    });
  }, [filteredCards, sortBy]);

  useEffect(() => {
    setVisibleCount(COLLECTION_PAGE_SIZE);
  }, [sortedCards]);

  const shownCards = sortedCards.slice(0, visibleCount);
  const hasMoreCards = visibleCount < sortedCards.length;
  const accents = useCollectionAccents(
    authToken,
    shownCards.map((card) => card.image),
  );

  useEffect(() => {
    const node = sentinelRef.current;
    if (!node || !hasMoreCards || typeof IntersectionObserver === "undefined") {
      return;
    }

    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        setVisibleCount((count) => count + COLLECTION_PAGE_SIZE);
      }
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, [hasMoreCards, shownCards.length]);

  useEffect(() => {
    if (activeCardId && !activeCard) {
      setActiveCardId(null);
    }
  }, [activeCardId, activeCard]);

  function handleCloseModal() {
    setActiveCardId(null);
  }

  function handleRemoveCard(cardId: string) {
    onRemoveCard(cardId);
    handleCloseModal();
  }

  return (
    <section className="screen">
      <ScreenHeader
        title="Your Collection"
      />

      <CollectionStats cards={sortedCards} />
      <div className="collection-toolbar">
        <CollectionSearch
          onChange={setSearch}
          onSortChange={setSortBy}
          sortBy={sortBy}
          value={search}
        />
        <div className="collection-view-toggle" role="group" aria-label="Collection layout">
          <button
            aria-pressed={layout === "grid"}
            onClick={() => setLayout("grid")}
            type="button"
          >
            Grid
          </button>
          <button
            aria-pressed={layout === "list"}
            onClick={() => setLayout("list")}
            type="button"
          >
            List
          </button>
        </div>
      </div>
      {shownCards.length ? (
        <>
          {layout === "grid" ? (
            <CollectionGrid
              accents={accents}
              cards={shownCards}
              onSelectCard={(card) => setActiveCardId(card.id)}
            />
          ) : (
            <CollectionList
              accents={accents}
              cards={shownCards}
              onSelectCard={(card) => setActiveCardId(card.id)}
            />
          )}
          {hasMoreCards ? <div ref={sentinelRef} className="collection-sentinel" /> : null}
        </>
      ) : (
        <p className="collection-empty">
          No cards matched “{search.trim()}”.
        </p>
      )}

      {activeCard ? (
        <div
          aria-modal="true"
          className="report-modal"
          onClick={(event) => {
            if (event.currentTarget === event.target) {
              handleCloseModal();
            }
          }}
          role="dialog"
        >
          <CollectionSelectionPanel
            card={activeCard}
            onQuantityChange={(quantity) =>
              onCardQuantityChange(activeCard.id, quantity)
            }
            onRemove={() => handleRemoveCard(activeCard.id)}
            onClose={handleCloseModal}
          />
        </div>
      ) : null}
    </section>
  );
}
