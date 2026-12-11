import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import Link from 'next/link'
import { ArrowLeft, ArrowRight, FileClock, ListTree } from 'lucide-react'
import { getExamPapers } from '@/lib/queries/tests'
import { hasSyllabus } from '@/lib/syllabus'
import { Button } from '@/components/ui/button'
import { PageHeader } from '@/components/page-header'
import { Mono, Panel } from '@/components/surfaces'
import { cn } from '@/lib/utils'
import { EmptyState } from '@/components/empty-state'
import { TestList } from '@/components/tests/test-list'
import { Breadcrumbs } from '@/components/courses/crumbs'

type Props = PageProps<'/tests/[exam]'>

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const data = await getExamPapers((await params).exam)
  return { title: data ? `${data.exam.name} papers` : 'Papers' }
}

/** An exam's previous-year papers, one year per page (?year=2024), newest year first. */
export default async function ExamPapersPage({ params, searchParams }: Props) {
  const slug = (await params).exam
  const sp = await searchParams
  const asked = typeof sp.year === 'string' ? Number.parseInt(sp.year, 10) : undefined
  const [data, syllabus] = await Promise.all([getExamPapers(slug, Number.isFinite(asked) ? asked : undefined), hasSyllabus(slug)])
  if (!data) notFound()
  const { exam, papers, years, year } = data
  const at = years.findIndex((y) => y.year === year)
  const newer = at > 0 ? years[at - 1] : null
  const older = at >= 0 && at < years.length - 1 ? years[at + 1] : null
  const href = (y: number) => `/tests/${exam.slug}?year=${y}`

  return (
    <>
      <Breadcrumbs root="tests" items={[]} current={exam.name} />
      <PageHeader
        title={exam.name}
        description={exam.description || undefined}
        actions={
          syllabus && (
            <Button asChild variant="secondary">
              <Link href={`/courses/syllabus/${exam.slug}`}>
                <ListTree aria-hidden />
                Syllabus
              </Link>
            </Button>
          )
        }
      />
      {papers.length === 0 ? (
        <Panel>
          <EmptyState icon={<FileClock />} title="No papers yet">
            {exam.name} previous-year papers appear here as soon as they are added.
          </EmptyState>
        </Panel>
      ) : (
        <div className="flex flex-col gap-4">
          {years.length > 1 && (
            <nav aria-label="Years" className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1">
              {years.map((y) => (
                <Link
                  key={y.year}
                  href={href(y.year)}
                  aria-current={y.year === year ? 'page' : undefined}
                  className={cn(
                    'focus-ring inline-flex shrink-0 items-baseline gap-1.5 rounded-lg border px-3 py-1.5 text-sm',
                    y.year === year ? 'border-foreground bg-foreground text-background' : 'border-hairline hover:bg-soft',
                  )}
                >
                  <Mono>{y.year}</Mono>
                  <span className={cn('text-[12px]', y.year === year ? 'opacity-70' : 'text-muted-foreground')}>{y.count}</span>
                </Link>
              ))}
            </nav>
          )}
          <section aria-labelledby="year-heading">
            <h2 id="year-heading" className="mb-3 text-lg font-semibold">
              {year} <span className="text-sm font-normal text-muted-foreground">· {papers.length} {papers.length === 1 ? 'paper' : 'papers'}</span>
            </h2>
            <Panel>
              <TestList tests={papers} empty={null} />
              {(newer || older) && (
                <nav aria-label="More years" className="mt-4 flex items-center justify-end gap-2 border-t border-hairline pt-4">
                  {newer && (
                    <Button variant="secondary" size="sm" asChild>
                      <Link href={href(newer.year)}>
                        <ArrowLeft />
                        {newer.year}
                      </Link>
                    </Button>
                  )}
                  {older && (
                    <Button size="sm" asChild>
                      <Link href={href(older.year)}>
                        {older.year}
                        <ArrowRight />
                      </Link>
                    </Button>
                  )}
                </nav>
              )}
            </Panel>
          </section>
        </div>
      )}
    </>
  )
}
