import { useEffect, useRef, useState } from "react";
import { unpack, type Workspace } from "../workspace";
import { setupChapters } from "../chapters";

// Leave the book mounted once opened so it keeps the current search and scroll.
export function Documentation({
  model,
  visible,
  target,
}: {
  model: Workspace;
  visible: boolean;
  target: string;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const reveal = useRef<(() => Promise<void>) | null>(null);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const reader = frame.current!;
    // In srcdoc the browser resolves fragments against the parent file.
    reader.onload = async () => {
      reader.contentDocument!.addEventListener("click", (event) => {
        const link = (event.target as Element).closest('a[href^="#"]');
        if (!link) return;
        event.preventDefault();
        const hash = link.getAttribute("href")!;
        if (hash === reader.contentWindow!.location.hash) reveal.current?.();
        else reader.contentWindow!.location.hash = hash;
      });
      if (reader.contentDocument!.getElementById("chapter")) {
        reveal.current = setupChapters(reader, model);
        try {
          await reveal.current();
        } catch (e) {
          setError(String(e));
          return;
        }
      }
      setReady(true);
    };
    unpack("book")
      .then((text) => {
        reader.srcdoc = text;
      })
      .catch((e) => setError(String(e)));
  }, []);
  useEffect(() => {
    if (!ready || !visible || !target) return;
    const reader = frame.current!;
    if (reader.contentWindow!.location.hash === "#" + target)
      reveal.current?.();
    else reader.contentWindow!.location.hash = target;
    reader.contentDocument
      ?.getElementById(target)
      ?.scrollIntoView({ block: "start" });
  }, [visible, ready, target]);
  return (
    <>
      <div id="loading" hidden={!visible || ready} role="status">
        {error || "Opening documentation…"}
      </div>
      <iframe
        hidden={!visible}
        id="reader"
        ref={frame}
        title="JVH documentation"
      />
    </>
  );
}
