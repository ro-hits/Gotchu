interface Props {
  /** The assistant's name, or '' when the store hasn't set one. */
  assistantName: string;
  /** The nudge text to show, or null to show none. */
  nudge: string | null;
  onOpen: () => void;
  onHideNudge: () => void;
}

/** The closed state: a round gold button, with an optional speech bubble beside it. */
export function Launcher({ assistantName, nudge, onOpen, onHideNudge }: Props) {
  return (
    <div class="launcher-row">
      {nudge && (
        <div class="nudge">
          <button type="button" class="nudge-text" onClick={onOpen}>
            {nudge}
          </button>
          <button type="button" class="nudge-close" aria-label="Hide message" onClick={onHideNudge}>
            ×
          </button>
        </div>
      )}
      <button
        type="button"
        class="launcher"
        aria-label={assistantName ? `Chat with ${assistantName}` : 'Open shopping assistant'}
        onClick={onOpen}
      >
        <span aria-hidden="true">✦</span>
      </button>
    </div>
  );
}
