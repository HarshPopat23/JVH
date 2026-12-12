import { useEffect, useRef, useState } from "react";
import { unpack } from "../workspace";

// Leave the book mounted once opened so it keeps the current search and scroll.
export function Documentation({
  visible,
  target,
}: {
  visible: boolean;
  target: string;
}) {
  const frame = useRef<HTMLIFrameElement>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const reader = frame.current!;
    // In srcdoc the browser resolves fragments against the parent file.
    reader.onload = () => {
      reader.contentDocument!.addEventListener("click", (event) => {
        const link = (event.target as Element).closest('a[href^="#"]');
        if (!link) return;
        event.preventDefault();
        reader.contentWindow!.location.hash = link.getAttribute("href")!;
      });
      setReady(true);
    };
    unpack("book").then((text) => {
      reader.srcdoc = text;
    });
  }, []);
  useEffect(() => {
    if (!ready || !visible || !target) return;
    const reader = frame.current!;
    reader.contentWindow!.location.hash = target;
    reader.contentDocument
      ?.getElementById(target)
      ?.scrollIntoView({ block: "start" });
  }, [visible, ready, target]);
  return (
    <>
      <div id="loading" hidden={!visible || ready} role="status">
        Opening documentation…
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
