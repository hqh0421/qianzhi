'use client'

import { useEffect, useState } from 'react'
import { useWorkflowEditorSelectedNodeId } from '@/features/workflows/store/use-workflow-editor-store-adapter'
import { VariableDropdown } from '../variable-dropdown'
import { VariableSelector } from '../variable-selector'
import type {
  ConditionComparisonOperator,
  ConditionLogicalOperator,
  ConditionValueType,
  IfElseCaseItem,
  IfElseConditionItem,
  IfElseConfigValue,
} from './types'
import { CONDITION_OPERATORS, CONDITION_VALUE_TYPES } from './types'
import { createConditionItem, operatorNeedsValue, parseVariableReference } from './utils'

function SelectorField({
  value,
  onChange,
}: {
  value: string[]
  onChange: (value: string[]) => void
}) {
  const [open, setOpen] = useState(false)
  const display = value.length ? `{{${value.join('.')}}}` : ''

  return (
    <div className="conditionSelectorField">
      <button className="conditionSelectorButton" onClick={() => setOpen((prev) => !prev)} type="button">
        <span className="conditionSelectorButtonLabel">
          {display || '选择变量'}
        </span>
      </button>
      <VariableDropdown
        open={open}
        onClose={() => setOpen(false)}
        onSelect={(rawValue) => {
          onChange(parseVariableReference(rawValue))
          setOpen(false)
        }}
      />
    </div>
  )
}

export function ConditionBuilderEditor({
  value,
  onChange,
}: {
  value: IfElseConfigValue
  onChange: (value: IfElseConfigValue) => void
}) {
  const selectedNodeId = useWorkflowEditorSelectedNodeId()
  const [draftConfig, setDraftConfig] = useState<IfElseConfigValue>(value)

  useEffect(() => {
    setDraftConfig(value)
  }, [selectedNodeId])

  const commit = (next: IfElseConfigValue) => {
    setDraftConfig(next)
    onChange(next)
  }

  const updateCase = (caseId: string, updater: (item: IfElseCaseItem) => IfElseCaseItem) => {
    commit({
      ...draftConfig,
      cases: draftConfig.cases.map((item) => (item.case_id === caseId ? updater(item) : item)),
    })
  }

  const addCondition = (caseId: string) => {
    updateCase(caseId, (item) => ({
      ...item,
      conditions: [...item.conditions, createConditionItem(item.conditions.length + 1)],
    }))
  }

  const addElifCase = () => {
    const nextIndex = draftConfig.cases.length + 1
    commit({
      ...draftConfig,
      cases: [
        ...draftConfig.cases,
        {
          case_id: `elif_${nextIndex}`,
          logical_operator: 'and',
          conditions: [createConditionItem(1)],
        },
      ],
    })
  }

  const removeCase = (caseId: string) => {
    if (draftConfig.cases.length <= 1) return
    commit({
      ...draftConfig,
      cases: draftConfig.cases.filter((item) => item.case_id !== caseId),
    })
  }

  const updateCondition = (
    caseId: string,
    conditionId: string,
    patch: Partial<IfElseConditionItem>,
  ) => {
    updateCase(caseId, (item) => ({
      ...item,
      conditions: item.conditions.map((condition) =>
        condition.id === conditionId ? { ...condition, ...patch } : condition
      ),
    }))
  }

  const removeCondition = (caseId: string, conditionId: string) => {
    updateCase(caseId, (item) => ({
      ...item,
      conditions: item.conditions.length <= 1 ? item.conditions : item.conditions.filter((condition) => condition.id !== conditionId),
    }))
  }

  const renderValueInput = (
    caseId: string,
    condition: IfElseConditionItem,
  ) => {
    const valueType: ConditionValueType = condition.value_type || 'text'
    if (valueType === 'number') {
      return (
        <input
          className="conditionValueInput"
          value={String(condition.value ?? '')}
          onChange={(event) => updateCondition(caseId, condition.id, { value: event.target.value })}
          placeholder="填写数字"
          type="number"
        />
      )
    }

    if (valueType === 'datetime') {
      return (
        <input
          className="conditionValueInput"
          value={String(condition.value ?? '')}
          onChange={(event) => updateCondition(caseId, condition.id, { value: event.target.value })}
          type="datetime-local"
        />
      )
    }

    if (valueType === 'variable') {
      return (
        <VariableSelector
          value={String(condition.value ?? '')}
          onChange={(nextValue) => updateCondition(caseId, condition.id, { value: nextValue })}
          placeholder="选择比较变量"
        />
      )
    }

    return (
      <input
        className="conditionValueInput"
        value={String(condition.value ?? '')}
        onChange={(event) => updateCondition(caseId, condition.id, { value: event.target.value })}
        placeholder="填写文本"
        type="text"
      />
    )
  }

  return (
    <div className="conditionBuilder">
      {draftConfig.cases.map((caseItem, caseIndex) => (
        <div className="conditionCaseCard" key={caseItem.case_id}>
          <div className="conditionCaseHeader">
            <div>
              <span className="conditionCaseLabel">{caseIndex === 0 ? 'IF' : `ELIF ${caseIndex}`}</span>
              <small>{caseIndex === 0 ? '满足以下条件时进入 IF 分支' : '附加条件分支'}</small>
            </div>
            <div className="conditionCaseActions">
              <select
                onChange={(event) => updateCase(caseItem.case_id, (item) => ({ ...item, logical_operator: event.target.value as ConditionLogicalOperator }))}
                value={caseItem.logical_operator}
              >
                <option value="and">AND</option>
                <option value="or">OR</option>
              </select>
              {caseIndex > 0 ? (
                <button className="conditionGhostBtn danger" onClick={() => removeCase(caseItem.case_id)} type="button">
                  删除分支
                </button>
              ) : null}
            </div>
          </div>

          <div className="conditionRuleList">
            {caseItem.conditions.map((condition, conditionIndex) => (
              <div className="conditionRuleRow" key={condition.id}>
                <div className="conditionRuleConnector">
                  {conditionIndex > 0 ? <span>{caseItem.logical_operator.toUpperCase()}</span> : null}
                </div>
                <div className="conditionRuleBody">
                  <div className="conditionRulePrimary">
                    <SelectorField
                      value={condition.variable_selector}
                      onChange={(nextSelector) => updateCondition(caseItem.case_id, condition.id, { variable_selector: nextSelector })}
                    />
                    <button
                      className="conditionIconBtn"
                      onClick={() => removeCondition(caseItem.case_id, condition.id)}
                      title="删除条件"
                      type="button"
                    >
                      ×
                    </button>
                  </div>
                  {operatorNeedsValue(condition.comparison_operator) ? (
                    <div className="conditionRuleSecondary">
                      <select
                        onChange={(event) => updateCondition(caseItem.case_id, condition.id, { comparison_operator: event.target.value as ConditionComparisonOperator })}
                        value={condition.comparison_operator}
                        className="conditionOperatorSelect"
                      >
                        {CONDITION_OPERATORS.map((item) => (
                          <option key={item.value} value={item.value}>
                            {item.label}
                          </option>
                        ))}
                      </select>
                      <select
                        className="conditionValueTypeSelect"
                        onChange={(event) => updateCondition(caseItem.case_id, condition.id, { value_type: event.target.value as ConditionValueType, value: '' })}
                        value={condition.value_type || 'text'}
                      >
                        {CONDITION_VALUE_TYPES.map((item) => (
                          <option key={item.value} value={item.value}>
                            {item.label}
                          </option>
                        ))}
                      </select>
                      {renderValueInput(caseItem.case_id, condition)}
                    </div>
                  ) : (
                    <div className="conditionRuleSecondary">
                      <select
                        onChange={(event) => updateCondition(caseItem.case_id, condition.id, { comparison_operator: event.target.value as ConditionComparisonOperator })}
                        value={condition.comparison_operator}
                        className="conditionOperatorSelect"
                      >
                        {CONDITION_OPERATORS.map((item) => (
                          <option key={item.value} value={item.value}>
                            {item.label}
                          </option>
                        ))}
                      </select>
                      <div className="conditionValuePlaceholder">该操作符无需填写值</div>
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="conditionCaseFooter">
            <button className="conditionGhostBtn" onClick={() => addCondition(caseItem.case_id)} type="button">
              + 添加条件
            </button>
          </div>
        </div>
      ))}

      <button className="conditionElifBtn" onClick={addElifCase} type="button">
        + ELIF
      </button>

      <div className="conditionElseCard">
        <span className="conditionCaseLabel">ELSE</span>
        <p>当前面板只配置条件本身。如果以上 case 均未命中，执行会自动走 `false / ELSE` 分支。</p>
      </div>
    </div>
  )
}
