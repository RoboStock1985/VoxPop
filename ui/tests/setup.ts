/**
 * Test bootstrap for `node --test` (no extra dependencies): Node strips the
 * TypeScript types itself; this hook adds the `.ts` extension the app's
 * bundler-style imports leave out, and gives modules that schedule timers
 * through `window` a minimal window.
 */
import { registerHooks } from 'node:module';

registerHooks({
  resolve(specifier, context, nextResolve) {
    const relative = specifier.startsWith('./') || specifier.startsWith('../');
    if (relative && !/\.[cm]?[jt]sx?$/.test(specifier)) {
      try {
        return nextResolve(`${specifier}.ts`, context);
      } catch {
        // Not a .ts module: fall through to the default resolution (and its error).
      }
    }
    return nextResolve(specifier, context);
  },
});

/** In-memory Web Storage: Node 24 has no localStorage without flags. */
class MemoryStorage implements Storage {
  private readonly items = new Map<string, string>();
  get length(): number {
    return this.items.size;
  }
  clear(): void {
    this.items.clear();
  }
  getItem(key: string): string | null {
    return this.items.get(key) ?? null;
  }
  key(index: number): string | null {
    return [...this.items.keys()][index] ?? null;
  }
  removeItem(key: string): void {
    this.items.delete(key);
  }
  setItem(key: string, value: string): void {
    this.items.set(key, String(value));
  }
}

const g = globalThis as unknown as { window?: unknown; localStorage?: Storage };
g.window ??= globalThis;
g.localStorage ??= new MemoryStorage();
