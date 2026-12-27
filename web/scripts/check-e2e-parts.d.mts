// Types for the unit test of check-e2e-parts.mjs.
export interface ListedTest {
  project: string;
  key: string;
}
export function problems(whole: ListedTest[], parts: Record<string, ListedTest[]>): string[];
export function partsOf(workflow: string): string[];
