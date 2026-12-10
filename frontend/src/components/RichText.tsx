import type { ReactNode } from "react";

// Rendu minimal et SÛR (aucun HTML brut n'est jamais injecté) : titres (#, ##), listes (-, 1.), **gras**, paragraphes.
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4 ? <strong key={i}>{part.slice(2, -2)}</strong> : <span key={i}>{part}</span>
  );
}

export default function RichText({ text, className = "" }: { text: string; className?: string }) {
  const blocks = (text || "").replace(/\r\n/g, "\n").split(/\n{2,}/).map((b) => b.trim()).filter(Boolean);
  return (
    <div className={`space-y-4 leading-relaxed text-slate-700 ${className}`}>
      {blocks.map((block, index) => {
        const lines = block.split("\n");
        // Vidéo : uniquement les vidéos du site, au format [[video:/v/xxx.mp4|/illustrations/xxx.svg]].
        const video = block.match(/^\[\[video:(\/v\/[a-z0-9-]+\.mp4)\|(\/illustrations\/[a-z0-9._-]+\.svg)\]\]$/i);
        if (video) {
          return (
            <figure key={index} className="overflow-hidden rounded-2xl bg-slate-900">
              <video src={video[1]} poster={video[2]} controls playsInline preload="metadata" className="h-auto w-full">
                Votre navigateur ne peut pas lire cette vidéo.
              </video>
            </figure>
          );
        }
        // Image : uniquement les illustrations du site (/illustrations/xxx.svg), jamais d'adresse externe.
        const image = block.match(/^!\[([^\]]*)\]\((\/illustrations\/[a-z0-9._-]+\.svg)\)$/i);
        if (image) {
          return (
            <figure key={index} className="overflow-hidden rounded-2xl">
              <img src={image[2]} alt={image[1]} loading="lazy" className="h-auto w-full" />
            </figure>
          );
        }
        if (/^#{1,3}\s/.test(block)) {
          const level = block.match(/^#+/)![0].length;
          const content = block.replace(/^#{1,3}\s+/, "");
          if (level === 1) return <h2 key={index} className="text-xl font-bold text-slate-900">{inline(content)}</h2>;
          return <h3 key={index} className="text-lg font-semibold text-slate-900">{inline(content)}</h3>;
        }
        if (lines.every((l) => /^[-*]\s+/.test(l))) {
          return (
            <ul key={index} className="list-disc space-y-1 pl-6">
              {lines.map((l, i) => <li key={i}>{inline(l.replace(/^[-*]\s+/, ""))}</li>)}
            </ul>
          );
        }
        if (lines.every((l) => /^\d+[.)]\s+/.test(l))) {
          return (
            <ol key={index} className="list-decimal space-y-1 pl-6">
              {lines.map((l, i) => <li key={i}>{inline(l.replace(/^\d+[.)]\s+/, ""))}</li>)}
            </ol>
          );
        }
        return (
          <p key={index}>
            {lines.map((l, i) => (
              <span key={i}>
                {i > 0 && <br />}
                {inline(l)}
              </span>
            ))}
          </p>
        );
      })}
    </div>
  );
}
