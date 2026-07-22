import { useEffect, useMemo, useRef, useState } from 'react'
import { ChevronDown, ChevronRight, Search, X } from 'lucide-react'
import type { CatalogModel, CatalogProvider } from '@/lib/model-catalog'
import ProviderIcon from './provider-icon'

export type DefaultModelOption = {
  model: CatalogModel
  provider: CatalogProvider
}

export default function DefaultModelSelect({
  ariaLabel,
  allowClear,
  disabled,
  onChange,
  onClear,
  options,
  value,
}: {
  ariaLabel: string
  allowClear?: boolean
  disabled?: boolean
  onChange: (model: CatalogModel) => void
  onClear?: () => void
  options: DefaultModelOption[]
  value: string
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [collapsedProviders, setCollapsedProviders] = useState<Set<string>>(new Set())
  const [collapsedInstances, setCollapsedInstances] = useState<Set<string>>(new Set())
  const rootRef = useRef<HTMLDivElement>(null)
  const selected = options.find(item => item.model.id === value)
  const filteredOptions = useMemo(() => {
    const normalized = query.trim().toLowerCase()
    if (!normalized)
      return options
    return options.filter(({ model, provider }) =>
      [model.name, model.modelId, provider.name].some(text => text.toLowerCase().includes(normalized)),
    )
  }, [options, query])
  const groupedOptions = useMemo(() => {
    const groups = new Map<string, { provider: CatalogProvider; models: CatalogModel[] }>()
    for (const { model, provider } of filteredOptions) {
      const group = groups.get(provider.id) || { provider, models: [] }
      group.models.push(model)
      groups.set(provider.id, group)
    }
    return Array.from(groups.values())
  }, [filteredOptions])

  useEffect(() => {
    function closeOnOutsideClick(event: MouseEvent) {
      if (rootRef.current && !rootRef.current.contains(event.target as Node))
        setOpen(false)
    }
    document.addEventListener('mousedown', closeOnOutsideClick)
    return () => document.removeEventListener('mousedown', closeOnOutsideClick)
  }, [])

  return (
    <div className="defaultModelSelect" ref={rootRef}>
      <button
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-label={ariaLabel}
        className={open ? 'defaultModelTrigger open' : 'defaultModelTrigger'}
        disabled={disabled}
        onClick={() => setOpen(current => !current)}
        type="button"
      >
        {selected ? (
          <span className="selectedModelLabel">
            <span className="miniProviderLogo"><ProviderIcon providerId={selected.provider.id} size={22} /></span>
            <strong>{selected.model.name}</strong>
            <em>default</em>
          </span>
        ) : (
          <span className="defaultModelPlaceholder">{options.length ? '请选择默认模型' : '暂无已启用模型'}</span>
        )}
        {allowClear && selected ? (
          <span
            aria-label={`清除${ariaLabel}`}
            className="defaultModelClear"
            onClick={(event) => {
              event.stopPropagation()
              onClear?.()
              setOpen(false)
            }}
            onKeyDown={(event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault()
                event.stopPropagation()
                onClear?.()
                setOpen(false)
              }
            }}
            role="button"
            tabIndex={0}
          >
            <X aria-hidden size={16} />
          </span>
        ) : <ChevronDown aria-hidden className={open ? 'selectChevron open' : 'selectChevron'} size={16} />}
      </button>

      {open && !disabled ? (
        <div className="defaultModelPopover">
          <label className="defaultModelSearch">
            <Search size={15} />
            <input autoFocus onChange={event => setQuery(event.target.value)} placeholder="搜索" value={query} />
          </label>
          <div aria-label={ariaLabel} className="defaultModelOptions" role="listbox">
            {groupedOptions.map(({ models, provider }) => (
              <div className="defaultModelGroup" key={provider.id}>
                <button className="defaultModelGroupHead" onClick={() => setCollapsedProviders(current => {
                  const next = new Set(current)
                  if (next.has(provider.id)) next.delete(provider.id)
                  else next.add(provider.id)
                  return next
                })} type="button">
                  {!query && collapsedProviders.has(provider.id) ? <ChevronRight size={14} /> : <ChevronDown size={14} />}
                  <span>{provider.name}</span>
                </button>
                {query || !collapsedProviders.has(provider.id) ? (
                  <div className="defaultModelInstance">
                    <button className="defaultModelInstanceHead" onClick={() => setCollapsedInstances(current => {
                      const next = new Set(current)
                      if (next.has(provider.id)) next.delete(provider.id)
                      else next.add(provider.id)
                      return next
                    })} type="button">
                      {!query && collapsedInstances.has(provider.id) ? <ChevronRight size={14} /> : <ChevronDown size={14} />}
                      <span>default</span>
                    </button>
                    {query || !collapsedInstances.has(provider.id) ? models.map(model => (
                      <button
                        aria-selected={model.id === value}
                        className={model.id === value ? 'defaultModelOption selected' : 'defaultModelOption'}
                        key={model.id}
                        onClick={() => {
                          onChange(model)
                          setOpen(false)
                          setQuery('')
                        }}
                        role="option"
                        type="button"
                      >
                        <span className="defaultModelLeafSpacer" aria-hidden="true" />
                        <span className="defaultModelOptionIcon"><ProviderIcon providerId={provider.id} size={22} /></span>
                        <span className="defaultModelOptionText"><strong>{model.name}</strong></span>
                      </button>
                    )) : null}
                  </div>
                ) : null}
              </div>
            ))}
            {filteredOptions.length === 0 ? <div className="defaultModelNoResult">没有匹配模型</div> : null}
          </div>
        </div>
      ) : null}
    </div>
  )
}
