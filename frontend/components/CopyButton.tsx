import { useState } from "react";
import { Copy, Check } from "lucide-react";
export function CopyButton({
  label,
  text,
}: {
  label: string;
  text: () => string;
}) {
  const [state, setState] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(text());
      setState("Copied");
    } catch {
      setState("Copy unavailable");
    }
    setTimeout(() => setState(""), 1800);
  }
  return (
    <button title={label} aria-label={label} onClick={copy}>
      {state === "Copied" ? <Check /> : <Copy />}
      {state && <span role="status">{state}</span>}
    </button>
  );
}
