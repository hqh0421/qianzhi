'use client'

import ModelCatalogSelect, {
  type ModelCatalogSelectOption,
} from '@/components/ui/model-catalog-select'
import type { CatalogModel } from '@/lib/model-catalog'

export type DefaultModelOption = ModelCatalogSelectOption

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
  return (
    <ModelCatalogSelect
      allowClear={allowClear}
      ariaLabel={ariaLabel}
      disabled={disabled}
      emptyLabel="请选择默认模型"
      onChange={onChange}
      onClear={onClear}
      options={options}
      value={value}
    />
  )
}
