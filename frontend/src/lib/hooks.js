import { useCallback, useEffect, useRef, useState } from "react";

/** Fetch `fn` on mount + whenever `deps` change + every `interval` ms. */
export function usePoll(fn, deps = [], interval = 4000) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  const run = useCallback(() => {
    return Promise.resolve()
      .then(() => fnRef.current())
      .then((d) => { setData(d); setError(null); })
      .catch((e) => setError(e))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    setLoading(true);
    run();
    if (!interval) return;
    const id = setInterval(run, interval);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { data, error, loading, reload: run };
}
