import { useCardColor } from "../../hooks/useCardColor";
import { CollectionCard } from "../../types/app";
import { formatCurrency } from "../../utils/format";

type CollectionGridProps = {
  cards: CollectionCard[];
  accents?: Record<string, string>;
  onSelectCard?: (card: CollectionCard) => void;
};

export function CollectionGrid({ cards, accents, onSelectCard }: CollectionGridProps) {
  const visibleCards = cards.filter((card) => card.quantity > 0);

  return (
    <div className="card-grid">
      {visibleCards.map((card) => (
        <CollectionGridCard
          accent={accents?.[card.image]}
          card={card}
          key={card.id}
          onSelectCard={onSelectCard}
        />
      ))}
    </div>
  );
}

function CollectionGridCard({
  accent,
  card,
  onSelectCard,
}: {
  accent?: string;
  card: CollectionCard;
  onSelectCard?: (card: CollectionCard) => void;
}) {
  const color = useCardColor(card.image) ?? accent ?? null;
  const frameStyle = color ? { backgroundColor: color, borderColor: color } : undefined;

  return (
    <article
      className="panel collection-card collection-card--interactive"
      aria-label={`Inspect ${card.name}`}
      onClick={() => onSelectCard?.(card)}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onSelectCard?.(card);
        }
      }}
      role="button"
      style={color ? { borderColor: color } : undefined}
      tabIndex={0}
    >
      <div className="collection-card__image" style={frameStyle}>
        <img alt={card.name} loading="lazy" src={card.image} />
        {card.quantity > 1 ? (
          <span className="collection-card__quantity">×{card.quantity}</span>
        ) : null}
        {card.grade ? <span className="grade-pill">{card.grade}</span> : null}
      </div>
      <div className="collection-card__body">
        <h2>{card.name}</h2>
        <p>
          {card.set} · {card.number}
        </p>
        <div className="collection-card__meta">
          <strong>{formatCurrency("USD", card.price)}</strong>
        </div>
      </div>
    </article>
  );
}
