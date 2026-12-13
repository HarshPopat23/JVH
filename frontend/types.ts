export type Ref = {
  key: string;
  literal: string;
  initial: number | null;
  dynamic: string;
  error: string;
  choices: [number, number][];
};
export type Schema = {
  id: string;
  file: number;
  lines: [number, number];
  name: string;
  title: string;
  kind: string;
  description: string;
  required: boolean | null;
  uri: string;
  pointer: string;
  relative: string;
  path: string;
  dialect: string;
  groups: [string, string, number[]][];
  notes: [string, string, string, string][];
  refs: Ref[];
};
export type Visit = {
  node: number;
  parent: number | null;
  via: string;
  pointer: string;
  scope: number;
  failure: string;
  checks: string[];
  decisions: string[];
};
export type Data = {
  trace: { name: string; mode?: string; valid: boolean; steps: Visit[] } | null;
  nodes: Schema[];
  files: { name: string; text: string[]; root: number }[];
  diagnostics: string[];
  complete: boolean | null;
  sites: number;
  routes: [number, number | null, string, number, number][];
  scopes: Record<number, [string, number | null][]>;
};
export type Card = {
  label: string;
  subtitle: string;
  node: number;
  children: number[];
  parent: number;
  edge: string;
  rows?: [string, string][];
  tone?: string;
  group?: boolean;
  link?: boolean;
};
export type Box = { id: number; x: number; y: number; parent: number };
export type LayoutRequest = {
  tree?: number[][];
  root: number;
  open: number[];
  focus: number;
  revision: number;
};
export const W = 246,
  H = 156;
