export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="bg-white border border-dashed border-stone-300 rounded-2xl px-6 py-12 text-center">
      {Icon && (
        <div className="mx-auto mb-3 h-11 w-11 rounded-2xl bg-amber-50 text-amber-700 flex items-center justify-center border border-amber-100">
          <Icon className="h-5 w-5" aria-hidden="true" />
        </div>
      )}
      <h3 className="text-sm font-bold text-[#1C2430]">{title}</h3>
      <p className="mt-1.5 text-sm text-stone-500 max-w-md mx-auto">{description}</p>
      {action && <div className="mt-5 flex justify-center">{action}</div>}
    </div>
  )
}
