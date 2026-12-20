import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";

import { ApiError, ME_KEY } from "@/api/client";
import { removeAllSecrets } from "@/lib/unmask";

/** Выход или истёкший вход: в браузере не остаётся ни таблиц соответствий, ни чужих данных. */
export function endSession(client: QueryClient): void {
  removeAllSecrets();
  client.setQueryData(ME_KEY, null);
  client.removeQueries({ predicate: (query) => query.queryKey[0] !== ME_KEY[0] });
  client.getMutationCache().clear();
}

export function createQueryClient(): QueryClient {
  const onError = (error: Error) => {
    if (error instanceof ApiError && error.status === 401) endSession(client);
  };
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
  });
  return client;
}
