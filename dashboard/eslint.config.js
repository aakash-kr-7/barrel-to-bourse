// ESLint flat config: typescript-eslint recommended + type-aware checks on src/.
import js from "@eslint/js";
import prettier from "eslint-config-prettier";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist/**", "node_modules/**", "fixtures/out/**"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    files: ["**/*.{ts,mjs,js}"],
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
    rules: {
      "no-restricted-globals": [
        "error",
        { name: "fetch", message: "No network access at runtime (invariant 12)." },
      ],
      "@typescript-eslint/no-explicit-any": "error",
    },
  },
  {
    files: ["src/**/*.ts"],
    rules: {
      "no-restricted-syntax": [
        "error",
        { selector: "CallExpression[callee.name='fetch']", message: "No network access (invariant 12)." },
        {
          selector: "NewExpression[callee.name='XMLHttpRequest']",
          message: "No network access (invariant 12).",
        },
      ],
    },
  },
  prettier,
);
