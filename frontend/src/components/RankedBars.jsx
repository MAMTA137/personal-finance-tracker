import { useState } from 'react'
import { formatINR } from '../utils/format'

// Ranked horizontal bars, largest first, in one hue (the bars compare sizes;
// the names carry identity). Hover shows the exact figures; click selects.
const BAR = '#257de0'
const BAR_DIM = '#b6d5f8'

const RankedBars = ({ items, selected, onSelect, unitLabel = 'transaction' }) => {
    const [hovered, setHovered] = useState(null)
    const max = Math.max(...items.map((i) => i.amount), 1)

    if (items.length === 0) return <p className="text-sm text-slate-500">Nothing spent in this period.</p>

    return (
        <ul className="space-y-1" onMouseLeave={() => setHovered(null)}>
            {items.map((item) => {
                const isSelected = selected === item.name
                const dimmed = selected && !isSelected
                const plural = item.count === 1 ? unitLabel : `${unitLabel}s`
                return (
                    <li key={item.name} className="relative">
                        <button
                            type="button"
                            onClick={onSelect ? () => onSelect(isSelected ? null : item.name) : undefined}
                            onMouseEnter={() => setHovered(item.name)}
                            onFocus={() => setHovered(item.name)}
                            onBlur={() => setHovered(null)}
                            disabled={!onSelect}
                            aria-pressed={onSelect ? isSelected : undefined}
                            className={`w-full rounded-md px-2 py-1.5 text-left ${onSelect ? 'hover:bg-slate-50 cursor-pointer' : 'cursor-default'} ${isSelected ? 'bg-slate-50 ring-1 ring-slate-300' : ''}`}
                        >
                            <div className="flex items-baseline justify-between gap-3 text-sm">
                                <span className={`truncate ${dimmed ? 'text-slate-400' : 'text-slate-800'}`}>{item.name}</span>
                                <span className={`shrink-0 tabular-nums ${dimmed ? 'text-slate-400' : 'text-slate-600'}`}>
                                    ₹{formatINR(item.amount)} <span className="text-slate-400">· {item.share}%</span>
                                </span>
                            </div>
                            <div className="mt-1 h-2.5">
                                <div
                                    className="h-2.5 rounded-r"
                                    style={{
                                        width: `${Math.max((item.amount / max) * 100, 1.5)}%`,
                                        background: dimmed ? BAR_DIM : BAR,
                                    }}
                                />
                            </div>
                        </button>
                        {hovered === item.name && (
                            <div
                                role="tooltip"
                                className="pointer-events-none absolute right-2 -top-8 z-10 whitespace-nowrap rounded-md bg-slate-900 px-2 py-1 text-xs text-white shadow"
                            >
                                {item.name}: ₹{formatINR(item.amount)} · {item.share}% · {item.count} {plural}
                            </div>
                        )}
                    </li>
                )
            })}
        </ul>
    )
}

export default RankedBars
