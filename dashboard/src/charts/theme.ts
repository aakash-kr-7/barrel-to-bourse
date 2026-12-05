import type { SeriesId } from "../types/contract";

export function token(name: string): string {
  return getComputedStyle(document.documentElement)
    .getPropertyValue("--" + name)
    .trim();
}

const seriesTokens: Record<SeriesId, string> = {
  brent_usd: "s-brent-usd",
  brent_inr: "s-brent-inr",
  usdinr: "s-usdinr",
  n50: "s-n50",
  n500: "s-n500",
};
export function seriesColour(id: SeriesId): string {
  return token(seriesTokens[id]);
}

export function chartTheme() {
  const axis = {
    axisLine: { lineStyle: { color: token("axis") } },
    axisLabel: { color: token("ink-3"), fontFamily: token("font-mono"), fontSize: 12 },
    splitLine: { lineStyle: { color: token("grid") } },
    nameTextStyle: { color: token("ink-2") },
  };
  return {
    color: Object.keys(seriesTokens).map((id) => seriesColour(id as SeriesId)),
    backgroundColor: token("surface"),
    textStyle: { fontFamily: token("font-sans"), color: token("ink") },
    valueAxis: axis,
    categoryAxis: axis,
    timeAxis: axis,
    tooltip: {
      backgroundColor: token("surface"),
      borderColor: token("rule"),
      borderWidth: 1,
      textStyle: { color: token("ink") },
      extraCssText: "box-shadow:none;",
    },
  };
}
