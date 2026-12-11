import { Dumbbell } from 'lucide-react'
import { startSectionPractice } from '@/app/(app)/actions'
import { ActionButton } from '@/components/action-button'
import { ProgressBar } from '@/components/progress-bar'
import { Mono } from '@/components/surfaces'
import { practiceSize, type SectionStat, type TestType } from '@/lib/analytics'
import { cn } from '@/lib/utils'

const pct = (x: number) => `${Math.round(x * 100)}%`

/** One section's score, with a one-click practice set for it. */
export function SectionCard({
  type,
  stat,
  tone,
  primary = false,
}: {
  type: TestType
  stat: SectionStat
  tone: 'correct' | 'wrong' | 'neutral'
  primary?: boolean
}) {
  const n = practiceSize(stat.available)
  return (
    <li className="flex flex-col gap-3 rounded-[14px] border border-hairline bg-panel p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          {stat.group && <p className="text-[12px] text-muted-foreground">{stat.group}</p>}
          <p className="font-semibold leading-snug">{stat.name}</p>
        </div>
        <Mono
          className={cn(
            'shrink-0 text-xl font-semibold',
            tone === 'correct' && 'text-correct-fg',
            tone === 'wrong' && 'text-wrong-fg',
          )}
        >
          {pct(stat.accuracy)}
        </Mono>
      </div>
      <ProgressBar value={stat.correct} max={stat.answered} label={`${stat.name}: ${pct(stat.accuracy)} right`} />
      <p className="text-[13px] text-muted-foreground">
        <Mono>{stat.correct}</Mono> right of <Mono>{stat.answered}</Mono> answered
      </p>
      {n > 0 && (
        <ActionButton
          size="sm"
          variant={primary ? 'primary' : 'secondary'}
          action={startSectionPractice.bind(null, type, stat.key)}
        >
          <Dumbbell aria-hidden />
          Practise {n} questions
        </ActionButton>
      )}
    </li>
  )
}
