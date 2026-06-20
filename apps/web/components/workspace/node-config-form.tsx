'use client'

import { useCallback, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Check, AlertTriangle } from 'lucide-react'
import { getNodeConfigFields } from '@/lib/node-config-schema'
import type { FieldDef } from '@/lib/node-config-schema'
import type { WorkflowNodeType } from '@/lib/workflows'

type Props = {
  nodeType: WorkflowNodeType
  config: Record<string, unknown>
  onChange: (config: Record<string, unknown>) => void
  disabled?: boolean
}

function JsonField({ field, value, onChange, disabled }: { field: FieldDef; value: unknown; onChange: (v: unknown) => void; disabled?: boolean }) {
  const [error, setError] = useState('')
  const text = typeof value === 'string' ? value : JSON.stringify(value ?? field.defaultValue ?? '', null, 2)

  const handleBlur = useCallback(
    (e: React.FocusEvent<HTMLTextAreaElement>) => {
      const raw = e.target.value.trim()
      if (!raw) {
        onChange(null)
        setError('')
        return
      }
      try {
        onChange(JSON.parse(raw))
        setError('')
      } catch {
        setError('JSON 格式错误')
      }
    },
    [onChange]
  )

  return (
    <div className="space-y-1">
      <Label className="text-xs text-muted-foreground">{field.label}</Label>
      <Textarea
        value={text}
        onBlur={handleBlur}
        placeholder={field.placeholder}
        disabled={disabled}
        rows={3}
        className="font-mono text-xs bg-muted/50 resize-y min-h-[60px]"
      />
      {error && (
        <p className="flex items-center gap-1 text-xs text-red-500">
          <AlertTriangle className="h-3 w-3" />
          {error}
        </p>
      )}
    </div>
  )
}

function FormField({ field, value, onChange, disabled }: { field: FieldDef; value: unknown; onChange: (v: unknown) => void; disabled?: boolean }) {
  switch (field.type) {
    case 'text':
      return (
        <div className="space-y-1">
          <Label className="text-xs text-muted-foreground">
            {field.label}
            {field.required && <span className="text-red-500 ml-0.5">*</span>}
          </Label>
          <Input
            value={(value as string) ?? ''}
            onChange={(e) => onChange(e.target.value)}
            placeholder={field.placeholder}
            disabled={disabled}
            className="h-8 text-sm"
          />
        </div>
      )
    case 'textarea':
      return (
        <div className="space-y-1">
          <Label className="text-xs text-muted-foreground">
            {field.label}
            {field.required && <span className="text-red-500 ml-0.5">*</span>}
          </Label>
          <Textarea
            value={(value as string) ?? ''}
            onChange={(e) => onChange(e.target.value)}
            placeholder={field.placeholder}
            disabled={disabled}
            rows={3}
            className="text-sm resize-y min-h-[60px]"
          />
        </div>
      )
    case 'number':
      return (
        <div className="space-y-1">
          <Label className="text-xs text-muted-foreground">
            {field.label}
            {field.required && <span className="text-red-500 ml-0.5">*</span>}
          </Label>
          <Input
            type="number"
            value={value != null ? String(value) : ''}
            onChange={(e) => onChange(e.target.value ? Number(e.target.value) : undefined)}
            placeholder={field.placeholder}
            disabled={disabled}
            className="h-8 text-sm"
          />
        </div>
      )
    case 'select':
      return (
        <div className="space-y-1">
          <Label className="text-xs text-muted-foreground">
            {field.label}
            {field.required && <span className="text-red-500 ml-0.5">*</span>}
          </Label>
          <Select
            value={(value as string) ?? ''}
            onValueChange={(v) => onChange(v)}
            disabled={disabled}
          >
            <SelectTrigger className="h-8 text-sm">
              <SelectValue placeholder={field.placeholder || `请选择${field.label}`} />
            </SelectTrigger>
            <SelectContent>
              {(field.options ?? []).map((opt) => (
                <SelectItem key={opt} value={opt} className="text-sm">
                  {opt}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      )
    case 'json':
      return <JsonField field={field} value={value} onChange={onChange} disabled={disabled} />
    default:
      return null
  }
}

export function NodeConfigForm({ nodeType, config, onChange, disabled }: Props) {
  const fields = getNodeConfigFields(nodeType)
  const [saved, setSaved] = useState(false)

  const handleFieldChange = useCallback(
    (key: string, value: unknown) => {
      setSaved(false)
      const next = { ...config, [key]: value }
      // 移除值为 null/undefined 的字段
      if (value === null || value === undefined) {
        delete next[key]
      }
      onChange(next)
    },
    [config, onChange]
  )

  const handleSave = useCallback(() => {
    setSaved(true)
    setTimeout(() => setSaved(false), 2000)
  }, [])

  if (fields.length === 0) {
    return (
      <div className="space-y-2">
        <p className="text-xs text-muted-foreground">此节点类型暂无可配置字段。</p>
        <p className="text-xs text-muted-foreground">配置内容：</p>
        <pre className="text-xs bg-muted/50 p-2 rounded overflow-auto max-h-40 whitespace-pre-wrap">
          {JSON.stringify(config, null, 2)}
        </pre>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      {fields.map((field) => {
        const value = config?.[field.key] ?? field.defaultValue
        return (
          <FormField
            key={field.key}
            field={field}
            value={value}
            onChange={(v) => handleFieldChange(field.key, v)}
            disabled={disabled}
          />
        )
      })}
      {!disabled && (
        <Button
          variant="outline"
          size="sm"
          className="w-full h-7 text-xs gap-1"
          onClick={handleSave}
        >
          {saved ? (
            <>
              <Check className="h-3 w-3" />
              已保存
            </>
          ) : (
            '保存配置'
          )}
        </Button>
      )}
    </div>
  )
}
