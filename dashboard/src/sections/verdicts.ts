// The three pre-registered decision tests as one-line verdicts (D-131). Shared by the
// summary ("why this action") and the decision-test chapter headings, so both always
// read the same outcome from the same result files. Words carry the outcome; colour and
// the ✓/✗ icon only repeat it.
import type { DataBundle } from "../types/contract";

export type VerdictKind = "pass" | "fail" | "neutral" | "pending";

export interface Verdict {
  id: "shock" | "hedge" | "model";
  anchor: string;
  title: string;
  question: string;
  kind: VerdictKind;
  word: string;
}

const icon: Record<VerdictKind, string> = { pass: "✓", fail: "✗", neutral: "?", pending: "…" };
export const verdictText = (v: Pick<Verdict, "kind" | "word">) => icon[v.kind] + " " + v.word;

export function verdicts(data: DataBundle): Verdict[] {
  const shock = data["results/decision_shock.json"];
  const hedge = data["results/decision_hedge.json"];
  const model = data["results/decision_model.json"];
  const shockDone = shock.status !== "pending";
  const passed = shockDone && shock.gate.length > 0 && shock.gate.every((row) => row.passed);
  const answer = hedge.confirmatory.answer;
  return [
    {
      id: "shock",
      anchor: "decision-shock",
      title: "Shock study",
      question: "After a sharp crude-in-rupees move, did losses become more likely?",
      kind: !shockDone ? "pending" : passed ? "pass" : "fail",
      word: !shockDone ? "Pending" : passed ? "Threshold met" : "Threshold not met",
    },
    {
      id: "hedge",
      anchor: "decision-hedge",
      title: "Hedge test",
      question: "Would a hedge switched on in rupee stress have cut tail losses?",
      kind:
        hedge.status === "pending" || answer === "pending"
          ? "pending"
          : answer === "yes"
            ? "pass"
            : answer === "no"
              ? "fail"
              : "neutral",
      word:
        hedge.status === "pending" || answer === "pending"
          ? "Pending"
          : answer === "yes"
            ? "Supported"
            : answer === "no"
              ? "Not supported"
              : "Inconclusive",
    },
    {
      id: "model",
      anchor: "decision-model",
      title: "Downside model",
      question: "Does crude-and-rupee data add warning beyond recent volatility?",
      kind:
        model.status === "pending" || model.verdict.value === "pending"
          ? "pending"
          : model.verdict.value === "skill"
            ? "pass"
            : "fail",
      word:
        model.status === "pending" || model.verdict.value === "pending"
          ? "Pending"
          : model.verdict.value === "skill"
            ? "Skill found"
            : "No better than simple baseline",
    },
  ];
}
