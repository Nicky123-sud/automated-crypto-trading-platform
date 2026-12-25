import { Button } from "./Button";

interface Props {
  hasMore: boolean;
  loading: boolean;
  failed?: boolean;
  onMore: () => void;
}

/** One page request at a time: the button is off while a request runs. */
export function Pagination({ hasMore, loading, failed = false, onMore }: Props) {
  return (
    <>
      {failed ? (
        <p className="muted" role="status">
          More could not be loaded. The rows above are all that was read.
        </p>
      ) : null}
      {hasMore ? (
        <Button onClick={onMore} disabled={loading} aria-busy={loading}>
          {loading ? "Loading older…" : "Show older"}
        </Button>
      ) : null}
    </>
  );
}
