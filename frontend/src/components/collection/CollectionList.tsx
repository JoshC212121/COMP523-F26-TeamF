import { useCardColor } from "../../hooks/useCardColor";
import { CollectionCard } from "../../types/app";
import { formatCurrency } from "../../utils/format";

type CollectionListProps = {
  cards: CollectionCard[];
  accents?: Record<string, string>;
  onSelectCard?: (card: CollectionCard) => void;
};

export function CollectionList({ cards, accents, onSelectCard }: CollectionListProps) {
  const visibleCards = cards.filter((card) => card.quantity > 0);

  return (
    <div className="collection-list">
      {visibleCards.map((card) => (
        <CollectionListRow
          accent={accents?.[card.image]}
          card={card}
          key={card.id}
          onSelectCard={onSelectCard}
        />
      ))}
    </div>
  );
}

function CollectionListRow({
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
      className="panel collection-list__row"
      aria-label={`Inspect ${card.name}`}
      onClick={() => onSelectCard?.(card)}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onSelectCard?.(card);
        }
      }}
      role="button"
      tabIndex={0}
    >
      <div className="collection-list__thumb" style={frameStyle}>
        <img alt="" loading="lazy" src={card.image} />
      </div>
      <div className="collection-list__name">
        <strong>{card.name}</strong>
        {card.grade ? <span>{card.grade}</span> : null}
      </div>
      <span>
        {card.set} · {card.number}
      </span>
      <span>{formatCurrency("USD", card.price)}</span>
      <span>×{card.quantity}</span>
    </article>
  );
}
