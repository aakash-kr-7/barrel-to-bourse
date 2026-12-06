import bank from "../../../docs/qa_bank.md?raw";
import { el, fact, factPart } from "../components/dom";
import type { Facts } from "../format/facts";

// D-148: Route questions to existing reviewed answers. Keep numbers bound to the frozen facts.
const topics = {
  1: "logs returns transform",
  2: "align join dates holidays missing calendar sample",
  3: "tri dividends prices index",
  5: "fbil rbi usd inr benchmark fixing federal reserve",
  6: "crude oil brent spot futures source",
  7: "cutoff latest date data ends",
  8: "anomalies outliers bad data errors dropped excluded",
  11: "uncertainty confidence interval newey west headline",
  17: "lags lead lag multiple testing timing",
  25: "broad large caps fifty nifty difference comparison",
  27: "recommendation no action trade hedge allocation",
  30: "monitor trigger threshold rupee stress decision exposure",
  33: "ai verified verification check event fact checked",
  34: "ai mistakes errors wrong invented links",
  39: "offline internet dashboard run",
  40: "filters explore signed off mode",
};
const ignored = new Set(
  "a an and are can did do does for how in is it me of on or so the to use was were what when which who why with would you".split(
    " ",
  ),
);
const tokens = (text: string) =>
  new Set((text.toLowerCase().match(/[a-z]+/g) ?? []).filter((word) => !ignored.has(word)));
const aliases = new Map([...bank.matchAll(/set ([A-Z]) = "([^"]+)"/g)].map(([, key, value]) => [key, value]));
const answers = [
  ...bank.matchAll(/^### (\d+)\. (.+)\r?\n\s*\*\*Answer\.\*\* ([\s\S]+?)(?=\r?\n\r?\n\*\*Trap\.)/gm),
].flatMap(([, number, title, body]) => {
  const terms = topics[Number(number) as keyof typeof topics];
  if (!terms || !title || !body) return [];
  return [
    {
      number: Number(number),
      title,
      body: body.replace(/\s+/g, " ").replace(/\s*\[(?:[DR]-\d+(?:, )?)+\]/g, ""),
      head: tokens(title),
      terms: tokens(terms),
    },
  ];
});
const expressions = /\{\{\s*(f|ci)\((?:"([^"]+)"|([A-Z])(?:\s*~\s*"([^"]+)")?)\)\s*\}\}/g;

export function questionBox(facts: Facts) {
  const available = answers.filter(
    ({ body }) =>
      !/\{[{%]|[%}]\}/.test(body.replace(expressions, "")) &&
      [...body.matchAll(expressions)].every(([, , literal, alias, tail]) =>
        facts.has(literal ?? (aliases.get(alias) ?? "") + (tail ?? "")),
      ),
  );
  const input = el("input");
  input.type = "search";
  input.id = "reviewer-question";
  input.placeholder = "Why keep the allocation?";
  input.autocomplete = "off";
  const submit = el("button", "button-solid", "Find answer");
  submit.type = "submit";
  const result = el("div", "question-box__answer");
  result.setAttribute("role", "status");
  const show = (answer: (typeof available)[number]) => {
    const paragraph = el("p");
    let end = 0;
    for (const match of answer.body.matchAll(expressions)) {
      const [whole, command, literal, alias, tail] = match;
      const id = literal ?? (aliases.get(alias) ?? "") + (tail ?? "");
      paragraph.append(answer.body.slice(end, match.index));
      if (command === "ci")
        paragraph.append(factPart(facts, id, "ci_low"), " to ", factPart(facts, id, "ci_high"));
      else paragraph.append(fact(facts, id));
      end = match.index + whole.length;
    }
    paragraph.append(answer.body.slice(end));
    result.replaceChildren(el("strong", "", answer.title), paragraph);
  };
  const form = el("form", "question-box__form", el("label", "control", "Your question", input), submit);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const words = tokens(input.value);
    const match = available
      .map((answer) => ({
        answer,
        score: [...words].reduce(
          (score, word) => score + (answer.head.has(word) ? 3 : answer.terms.has(word) ? 1 : 0),
          0,
        ),
      }))
      .sort((a, b) => b.score - a.score)[0];
    if (match && match.score >= Math.max(1, words.size / 2)) show(match.answer);
    else {
      const more = el("a", "", "open the data and sources audit");
      more.href = "#audit";
      result.replaceChildren(
        el("p", "", "No close match in the review notes. Choose a question below or ", more, "."),
      );
    }
  });
  const examples = el(
    "div",
    "question-box__examples",
    ...available
      .filter(({ number }) => [6, 27, 30, 34].includes(number))
      .map((answer) => {
        const button = el("button", "button-quiet", answer.title);
        button.type = "button";
        button.addEventListener("click", () => {
          input.value = answer.title;
          show(answer);
        });
        return button;
      }),
  );
  return el(
    "div",
    "pv-stack question-box",
    el("h3", "", "Ask a question"),
    el(
      "p",
      "pv-muted",
      "Search a selection of reviewed answers offline. The dashboard uses the study’s checked numbers.",
    ),
    form,
    result,
    examples,
  );
}
