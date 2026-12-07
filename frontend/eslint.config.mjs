import tseslint from "typescript-eslint";

export default [
  { ignores: ["dist/**", "coverage/**", "src/features/account/schema.d.ts"] },
  ...tseslint.configs.recommended,
  {
    files: ["**/*.{mjs,ts,tsx,mts}"],
    rules: {
      "no-unreachable": "error",
      "no-duplicate-case": "error",
      "no-constant-binary-expression": "error",
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_" }],
    },
  },
];
