import { Loader2 } from 'lucide-react'

const VARIANTS = {
  primary:
    'bg-[#C25E00] text-white hover:bg-[#A64F00] focus-visible:ring-amber-600 shadow-sm border border-transparent',
  dark:
    'bg-[#1C2430] text-white hover:bg-[#2A3546] focus-visible:ring-slate-700 shadow-sm border border-transparent',
  secondary:
    'bg-[#0F5E59] text-white hover:bg-[#0B4A46] focus-visible:ring-teal-700 shadow-sm border border-transparent',
  outline:
    'bg-white text-[#1C2430] border border-stone-300 hover:bg-stone-50 hover:border-stone-400 focus-visible:ring-amber-600',
  ghost:
    'bg-transparent text-stone-700 hover:bg-stone-100 focus-visible:ring-stone-400 border border-transparent',
  danger:
    'bg-rose-600 text-white hover:bg-rose-700 focus-visible:ring-rose-600 shadow-sm border border-transparent',
  dangerOutline:
    'bg-white text-rose-700 border border-rose-300 hover:bg-rose-50 focus-visible:ring-rose-500',
}

const SIZES = {
  sm: 'px-3 py-1.5 text-xs font-semibold rounded-lg gap-1.5',
  md: 'px-4 py-2.5 text-sm font-semibold rounded-xl gap-2',
  lg: 'px-5 py-3 text-sm font-semibold rounded-xl gap-2',
}

export function Button({
  children,
  variant = 'primary',
  size = 'md',
  loading = false,
  disabled = false,
  className = '',
  type = 'button',
  ...props
}) {
  return (
    <button
      type={type}
      disabled={disabled || loading}
      className={`inline-flex items-center justify-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer ${VARIANTS[variant] ?? VARIANTS.primary} ${SIZES[size] ?? SIZES.md} ${className}`}
      {...props}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin shrink-0" aria-hidden="true" />}
      {children}
    </button>
  )
}
