import Link from 'next/link'
import { cn } from '@/lib/utils'

const TABS = [
  { key: 'attempts', href: '/past', label: 'My attempts' },
  { key: 'analytics', href: '/past/analytics', label: 'Analytics' },
] as const

/** The Attempts screen's two views, as links (each is its own page). */
export function PastTabs({ current }: { current: (typeof TABS)[number]['key'] }) {
  return (
    <nav aria-label="Attempts views" className="inline-flex w-fit gap-1 rounded-full border border-hairline bg-soft p-1">
      {TABS.map((t) => (
        <Link
          key={t.key}
          href={t.href}
          aria-current={t.key === current ? 'page' : undefined}
          className={cn(
            'focus-ring rounded-full px-4 py-1.5 text-sm font-medium',
            t.key === current ? 'bg-panel text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground',
          )}
        >
          {t.label}
        </Link>
      ))}
    </nav>
  )
}
