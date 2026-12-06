import { FormEvent, useState } from "react";
import { searchScrydex } from "../../repositories/scanRepository";
import { BatchCardOption } from "../../types/app";

type CardCorrectionSearchProps = {
  authToken: string | null;
  onSelect: (option: BatchCardOption) => void;
};

export function CardCorrectionSearch({ authToken, onSelect }: CardCorrectionSearchProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<BatchCardOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = query.trim();
    if (trimmed.length < 2 || loading) {
      return;
    }
    if (!authToken) {
      setError("Sign in to search Scrydex.");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const matches = await searchScrydex(authToken, trimmed);
      setResults(matches);
      if (matches.length === 0) {
        setError("No Scrydex cards matched that name.");
      }
    } catch (caught) {
      setResults([]);
      setError(caught instanceof Error ? caught.message : "Scrydex search failed.");
    } finally {
      setLoading(false);
    }
  }

  if (!open) {
    return (
      <button className="secondary-button" onClick={() => setOpen(true)} type="button">
        Wrong card?
      </button>
    );
  }

  return (
    <form className="card-correction" onSubmit={(event) => void handleSubmit(event)}>
      <label>
        <span className="sr-only">Search Scrydex</span>
        <input
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search Scrydex by name"
          value={query}
        />
      </label>
      <button className="secondary-button" disabled={loading} type="submit">
        {loading ? "Searching..." : "Search"}
      </button>
      {error ? <p className="batch-card__warning">{error}</p> : null}
      {results.length ? (
        <ul>
          {results.map((option) => (
            <li key={option.id}>
              <button
                onClick={() => {
                  onSelect(option);
                  setOpen(false);
                }}
                type="button"
              >
                {option.name} · {option.set_name}
                {option.number ? ` · #${option.number}` : ""}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </form>
  );
}
