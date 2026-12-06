import { useEffect, useState } from "react";
import { getCollectionRepository } from "../repositories/collectionRepository";

export function useCollectionAccents(authToken: string | null, images: string[]) {
  const [colors, setColors] = useState<Record<string, string | null>>({});
  const key = [...new Set(images.filter(Boolean))].sort().join("\n");

  useEffect(() => {
    if (!authToken || !key) {
      return;
    }
    const missing = key.split("\n").filter((url) => !(url in colors));
    if (missing.length === 0) {
      return;
    }

    let cancelled = false;
    void getCollectionRepository()
      .getCardColors(authToken, missing)
      .then((next) => {
        if (cancelled) {
          return;
        }
        setColors((current) => {
          const merged = { ...current };
          for (const url of missing) {
            merged[url] = next[url] ?? null;
          }
          return merged;
        });
      })
      .catch(() => {
        if (cancelled) {
          return;
        }
        setColors((current) => {
          const merged = { ...current };
          for (const url of missing) {
            merged[url] ??= null;
          }
          return merged;
        });
      });

    return () => {
      cancelled = true;
    };
  }, [authToken, colors, key]);

  return Object.fromEntries(
    Object.entries(colors).filter((entry): entry is [string, string] => Boolean(entry[1])),
  );
}
