import type { Metadata } from 'next'
import type { ReactNode } from 'react'
import Link from 'next/link'
import { ChartNoAxesColumn, TrendingDown, TrendingUp } from 'lucide-react'
import { getAnalytics } from '@/lib/queries/analytics'
import { isTestType, MIN_ANSWERS, TEST_TYPES } from '@/lib/analytics'
import { PageHeader } from '@/components/page-header'
import { Panel } from '@/components/surfaces'
import { EmptyState } from '@/components/empty-state'
import { StatTile } from '@/components/stat-tile'
import { Button } from '@/components/ui/button'
import { PastTabs } from '@/components/tests/past-tabs'
import { SectionCard } from '@/components/tests/section-card'
import { cn } from '@/lib/utils'

export const metadata: Metadata = { title: 'Analytics' }

/**
 * Strongest and weakest sections for one test type (?type=jee), from every answer the person has given, each with
 * a one-click 20-question practice set.
 */
export default async function AnalyticsPage({ searchParams }: PageProps<'/past/analytics'>) {
  const sp = await searchParams
  const asked = isTestType(sp.type) ? sp.type : null
  const a = await getAnalytics(asked)
  const meta = TEST_TYPES.find((t) => t.slug === a.type)!

  return (
    <>
      <PageHeader title="My Attempts" description="Every test you have taken, and how you are doing in each section." />
      <div className="mb-6">
        <PastTabs current="analytics" />
      </div>

      <div className="flex flex-col gap-6">
        <nav aria-label="Test type" className="flex flex-wrap gap-1.5">
          {TEST_TYPES.map((t) => (
            <Link
              key={t.slug}
              href={`/past/analytics?type=${t.slug}`}
              aria-current={t.slug === a.type ? 'page' : undefined}
              className={cn(
                'focus-ring rounded-lg border px-3.5 py-1.5 text-sm font-medium',
                t.slug === a.type ? 'border-foreground bg-foreground text-background' : 'border-hairline hover:bg-soft',
              )}
            >
              {t.name}
            </Link>
          ))}
        </nav>

        {a.answered === 0 ? (
          <Panel>
            <EmptyState
              icon={<ChartNoAxesColumn />}
              title={`No ${meta.name} answers yet`}
              action={
                <Button asChild>
                  <Link href="/tests">Take a test</Link>
                </Button>
              }
            >
              Take a {meta.name} test or practise its {meta.sections}. Once a section has {MIN_ANSWERS} answers, it shows up
              here with your strongest and weakest.
            </EmptyState>
          </Panel>
        ) : (
          <>
            <div className="grid grid-cols-3 gap-3">
              <StatTile label="Answered" value={a.answered} />
              <StatTile label="Right" value={`${Math.round((a.correct / a.answered) * 100)}%`} sub={`${a.correct} of ${a.answered}`} />
              <StatTile label="Ranked" value={a.ranked.length} sub="sections" />
            </div>

            {a.ranked.length === 0 ? (
              <Panel>
                <EmptyState icon={<ChartNoAxesColumn />} title="Keep going">
                  A section is ranked once it has {MIN_ANSWERS} answers. Practise a little more and your strongest and weakest
                  sections appear here.
                </EmptyState>
              </Panel>
            ) : (
              <div className="grid gap-6 lg:grid-cols-2">
                <Section
                  id="weakest"
                  title="Weakest"
                  icon={<TrendingDown className="size-4 text-wrong-fg" aria-hidden />}
                  note="Practise these first."
                >
                  {a.weakest.length ? (
                    a.weakest.map((s, i) => <SectionCard key={s.key} type={a.type} stat={s} tone="wrong" primary={i === 0} />)
                  ) : (
                    <li className="text-sm text-muted-foreground">Rank one more section to see your weakest.</li>
                  )}
                </Section>
                <Section
                  id="strongest"
                  title="Strongest"
                  icon={<TrendingUp className="size-4 text-correct-fg" aria-hidden />}
                  note="Keep them sharp."
                >
                  {a.strongest.map((s) => (
                    <SectionCard key={s.key} type={a.type} stat={s} tone="correct" />
                  ))}
                </Section>
              </div>
            )}

            {a.ranked.length + a.building.length > a.strongest.length + a.weakest.length && (
              <section aria-labelledby="all-sections">
                <h2 id="all-sections" className="mb-3 text-lg font-semibold">
                  Every section
                </h2>
                <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {[...a.ranked, ...a.building].map((s) => (
                    <SectionCard key={s.key} type={a.type} stat={s} tone="neutral" />
                  ))}
                </ul>
                {a.building.length > 0 && (
                  <p className="mt-3 text-[13px] text-muted-foreground">
                    The last {a.building.length === 1 ? 'section has' : `${a.building.length} sections have`} fewer than{' '}
                    {MIN_ANSWERS} answers, so {a.building.length === 1 ? 'it is' : 'they are'} not ranked yet.
                  </p>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </>
  )
}

function Section({
  id,
  title,
  icon,
  note,
  children,
}: {
  id: string
  title: string
  icon: ReactNode
  note: string
  children: ReactNode
}) {
  return (
    <section aria-labelledby={id}>
      <div className="mb-3 flex items-baseline justify-between gap-3">
        <h2 id={id} className="flex items-center gap-2 text-lg font-semibold">
          {icon}
          {title}
        </h2>
        <p className="text-[13px] text-muted-foreground">{note}</p>
      </div>
      <ul className="flex flex-col gap-3">{children}</ul>
    </section>
  )
}
