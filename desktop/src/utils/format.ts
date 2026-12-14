/**
 * Safely extract clean human-readable labels from backend metadata arrays
 * (which may contain plain strings or objects like { name, version, source, path, target }).
 * Guarantees `[object Object]` is never rendered anywhere in OMNIS V2.
 */
export function formatMetadataItem(item: unknown): string {
  if (typeof item === "string") return item.trim();
  if (typeof item === "number" || typeof item === "boolean") return String(item);
  if (item && typeof item === "object") {
    const rec = item as Record<string, unknown>;
    const primary =
      rec.name
      ?? rec.package
      ?? rec.module
      ?? rec.target
      ?? rec.path
      ?? rec.label
      ?? rec.title
      ?? rec.id;
    if (typeof primary === "string" && primary.trim()) {
      const ver = typeof rec.version === "string" && rec.version.trim() ? ` ${rec.version.trim()}` : "";
      return `${primary.trim()}${ver}`;
    }
    if (typeof primary === "number") return String(primary);
  }
  return "";
}

export function extractLabelList(...sources: unknown[]): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const src of sources) {
    if (!Array.isArray(src)) continue;
    for (const item of src) {
      const label = formatMetadataItem(item);
      if (!label || label === "[object Object]") continue;
      const key = label.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(label);
    }
  }
  return out;
}
