export function LoadingCardList({ count = 3 }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading content">
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="bg-white border border-stone-200 rounded-2xl p-5 animate-pulse space-y-3"
        >
          <div className="flex items-center justify-between gap-4">
            <div className="h-4 w-40 bg-stone-200 rounded" />
            <div className="h-5 w-24 bg-stone-200 rounded-full" />
          </div>
          <div className="h-3 w-3/4 bg-stone-100 rounded" />
          <div className="h-3 w-1/2 bg-stone-100 rounded" />
        </div>
      ))}
    </div>
  )
}
