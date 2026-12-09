import type { ReactNode } from 'react';
import { Icon } from './Icon';
import type { IconName } from './icons';

/** One icon, one title, one line, at most one action (SPEC 18.7.1, PLAN 4.4). */
export function EmptyState({ icon, title, line, action }: { icon: IconName; title: string; line?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-12 text-center">
      <Icon name={icon} size={28} className="text-ink-3" />
      <h2 className="text-lg font-medium text-ink">{title}</h2>
      {line ? <p className="max-w-[48ch] text-sm text-ink-2">{line}</p> : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}
