import { useLayoutEffect } from "react";

export function RouteDocumentTitle({ title }: { title: string }) {
  useLayoutEffect(() => {
    const nextTitle =
      title === "Dr.Claw" || title === "Dr.Claw Console"
        ? "Dr.Claw Console"
        : `${title} · Dr.Claw`;
    document.title = nextTitle;
    document.dispatchEvent(
      new CustomEvent("qwenpaw:document-title-change", {
        detail: nextTitle,
      }),
    );
  }, [title]);

  return null;
}
