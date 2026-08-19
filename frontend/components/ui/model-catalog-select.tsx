'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ChevronDown, ChevronRight, Search, X } from 'lucide-react'
import type { CatalogModel, CatalogProvider } from '@/lib/model-catalog'
import ProviderIcon from '@/features/model-settings/components/provider-icon'
import styles from './model-catalog-select.module.css'

export type ModelCatalogSelectOption = {
  model: CatalogModel
  provider: CatalogProvider
}

type PopoverPosition = {
  left: number
  top?: number
  bottom?: number
  width: number
}

export default function ModelCatalogSelect({
  allowClear,
  ariaLabel,
  disabled,
  emptyLabel = '使用全局默认模型',
  onChange,
  onClear,
  options,
  selectedSuffix = 'default',
  value,
}: {
  allowClear?: boolean
  ariaLabel: string
  disabled?: boolean
  emptyLabel?: string
  onChange: (model: CatalogModel) => void
  onClear?: () => void
  options: ModelCatalogSelectOption[]
  selectedSuffix?: string
  value: string
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [collapsedProviders, setCollapsedProviders] = useState<Set<string>>(new Set())
  const [collapsedInstances, setCollapsedInstances] = useState<Set<string>>(new Set())
  const [position, setPosition] = useState<PopoverPosition | null>(null)
  const rootRef = useRef<HTMLDivElement>(null)
  const popoverRef = useRef<HTMLDivElement>(null)
  const selected = options.find(item => item.model.id === value)

  const filteredOptions = useMemo(() => {
    const normalized = query.trim().toLowerCase()
    if (!normalized) return options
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
    if (!open) return

    function updatePosition() {
      const rect = rootRef.current?.getBoundingClientRect()
      if (!rect) return
      const edge = 12
      const width = Math.min(Math.max(rect.width, 320), window.innerWidth - edge * 2)
      const left = Math.min(Math.max(edge, rect.left), window.innerWidth - width - edge)
      const availableBelow = window.innerHeight - rect.bottom
      setPosition(
        availableBelow >= 300 || rect.top < availableBelow
          ? { left, top: rect.bottom + 5, width }
          : { left, bottom: window.innerHeight - rect.top + 5, width },
      )
    }

    function closeOnOutsideClick(event: MouseEvent) {
      const target = event.target as Node
      if (!rootRef.current?.contains(target) && !popoverRef.current?.contains(target)) {
        setOpen(false)
      }
    }

    updatePosition()
    document.addEventListener('mousedown', closeOnOutsideClick)
    window.addEventListener('resize', updatePosition)
    window.addEventListener('scroll', updatePosition, true)
    return () => {
      document.removeEventListener('mousedown', closeOnOutsideClick)
      window.removeEventListener('resize', updatePosition)
      window.removeEventListener('scroll', updatePosition, true)
    }
  }, [open])

  function selectModel(model: CatalogModel) {
    onChange(model)
    setOpen(false)
    setQuery('')
  }

  function clearSelection() {
    onClear?.()
    setOpen(false)
    setQuery('')
  }

  const popover = open && !disabled && position ? (
    <div
      className={styles.popover}
      ref={popoverRef}
      style={{
        left: position.left,
        top: position.top,
        bottom: position.bottom,
        width: position.width,
      }}
    >
      <label className={styles.search}>
        <Search size={15} />
        <input autoFocus onChange={event => setQuery(event.target.value)} placeholder="搜索模型" value={query} />
      </label>
      <div aria-label={ariaLabel} className={styles.options} role="listbox">
        {allowClear ? (
          <button
            aria-selected={!value}
            className={`${styles.defaultOption} ${!value ? styles.selected : ''}`}
            onClick={clearSelection}
            role="option"
            type="button"
          >
            {emptyLabel}
          </button>
        ) : null}
        {groupedOptions.map(({ models, provider }) => (
          <div className={styles.group} key={provider.id}>
            <button
              className={styles.groupHead}
              onClick={() => setCollapsedProviders(current => {
                const next = new Set(current)
                if (next.has(provider.id)) next.delete(provider.id)
                else next.add(provider.id)
                return next
              })}
              type="button"
            >
              {!query && collapsedProviders.has(provider.id) ? <ChevronRight size={14} /> : <ChevronDown size={14} />}
              <span>{provider.name}</span>
            </button>
            {query || !collapsedProviders.has(provider.id) ? (
              <div className={styles.instance}>
                <button
                  className={styles.instanceHead}
                  onClick={() => setCollapsedInstances(current => {
                    const next = new Set(current)
                    if (next.has(provider.id)) next.delete(provider.id)
                    else next.add(provider.id)
                    return next
                  })}
                  type="button"
                >
                  {!query && collapsedInstances.has(provider.id) ? <ChevronRight size={14} /> : <ChevronDown size={14} />}
                  <span>default</span>
                </button>
                {query || !collapsedInstances.has(provider.id) ? models.map(model => (
                  <button
                    aria-selected={model.id === value}
                    className={`${styles.option} ${model.id === value ? styles.selected : ''}`}
                    key={model.id}
                    onClick={() => selectModel(model)}
                    role="option"
                    type="button"
                  >
                    <span className={styles.optionIcon}><ProviderIcon providerId={provider.id} size={22} /></span>
                    <span className={styles.optionText}>
                      <strong>{model.name}</strong>
                      {model.modelId !== model.name ? <small>{model.modelId}</small> : null}
                    </span>
                  </button>
                )) : null}
              </div>
            ) : null}
          </div>
        ))}
        {filteredOptions.length === 0 ? <div className={styles.noResult}>没有匹配模型</div> : null}
      </div>
    </div>
  ) : null

  return (
    <div className={styles.root} ref={rootRef}>
      <button
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-label={ariaLabel}
        className={`${styles.trigger} ${open ? styles.open : ''}`}
        disabled={disabled}
        onClick={() => setOpen(current => !current)}
        type="button"
      >
        {selected ? (
          <span className={styles.selectedLabel}>
            <span className={styles.providerLogo}><ProviderIcon providerId={selected.provider.id} size={22} /></span>
            <strong>{selected.model.name}</strong>
            {selectedSuffix ? <em>{selectedSuffix}</em> : null}
          </span>
        ) : (
          <span className={styles.placeholder}>{options.length ? emptyLabel : '暂无已启用模型'}</span>
        )}
        {allowClear && selected ? (
          <span
            aria-label={`清除${ariaLabel}`}
            className={styles.clear}
            onClick={(event) => {
              event.stopPropagation()
              clearSelection()
            }}
            onKeyDown={(event) => {
              if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault()
                event.stopPropagation()
                clearSelection()
              }
            }}
            role="button"
            tabIndex={0}
          >
            <X aria-hidden size={16} />
          </span>
        ) : <ChevronDown aria-hidden className={`${styles.chevron} ${open ? styles.chevronOpen : ''}`} size={16} />}
      </button>
      {typeof document !== 'undefined' && popover ? createPortal(popover, document.body) : null}
    </div>
  )
}
