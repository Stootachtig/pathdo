// Code checker settings for Path-Doer (used by scripts/lint/check.sh and the pipeline).
// Errors stop a build: names that don't exist, duplicate keys or functions, unreachable code and similar mistakes.
// Unused names are only reported as warnings.
import globals from "globals";
const rules = {
  "no-undef": "error", "no-dupe-keys": "error", "no-redeclare": "error", "no-unreachable": "error",
  "no-dupe-else-if": "error", "no-self-assign": "error", "no-func-assign": "error", "no-const-assign": "error",
  "no-duplicate-case": "error", "use-isnan": "error", "valid-typeof": "error", "no-unsafe-negation": "error",
  "no-loss-of-precision": "error", "no-cond-assign": ["error", "except-parens"],
  "no-unused-vars": ["warn", { args: "none", caughtErrors: "none" }],
};
export default [
  { files: ["app.js"], languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: { ...globals.browser } }, rules },
  { files: ["server/**/*.js"], languageOptions: { ecmaVersion: 2022, sourceType: "commonjs", globals: { ...globals.node } }, rules },
  { files: ["sw.js"], languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: { ...globals.serviceworker } }, rules },
];
