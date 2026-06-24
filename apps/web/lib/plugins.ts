import {
  Bot,
  Brain,
  Braces,
  CalendarClock,
  Code2,
  Database,
  GitBranch,
  Globe2,
  Mail,
  MessageSquareText,
  PlugZap,
  Radio,
  WandSparkles
} from 'lucide-react'
import type { WorkflowNodeType } from './workflows'

export type WorkflowPlugin = {
  type: WorkflowNodeType
  label: string
  description: string
  group: '触发器' | '模型能力' | '逻辑控制' | '数据处理' | '系统集成' | '输出通知'
  accent: string
  icon: typeof Bot
}

export const workflowPlugins: WorkflowPlugin[] = [
  {
    type: 'schedule',
    label: '定时触发',
    description: '按固定时间、间隔或业务日历自动启动工作流。',
    group: '触发器',
    accent: '#2563eb',
    icon: CalendarClock
  },
  {
    type: 'webhook',
    label: '事件回调',
    description: '接收外部系统事件，例如表单提交、订单变更或审批回调。',
    group: '触发器',
    accent: '#0ea5e9',
    icon: Radio
  },
  {
    type: 'trigger',
    label: '手动触发',
    description: '由用户在工作台手动运行一次工作流。',
    group: '触发器',
    accent: '#4f46e5',
    icon: PlugZap
  },
  {
    type: 'input',
    label: '整理输入',
    description: '清洗、归纳和结构化用户输入或上游数据。',
    group: '数据处理',
    accent: '#64748b',
    icon: Braces
  },
  {
    type: 'knowledge',
    label: '知识库检索',
    description: '检索企业知识库、文档、制度和业务资料。',
    group: '数据处理',
    accent: '#0d9488',
    icon: Database
  },
  {
    type: 'llm',
    label: '大模型',
    description: '调用当前模型配置完成生成、推理、分类或抽取。',
    group: '模型能力',
    accent: '#7c3aed',
    icon: Brain
  },
  {
    type: 'tool',
    label: '工具调用',
    description: '调用平台内置工具、协议工具或后续企业私有工具。',
    group: '模型能力',
    accent: '#a855f7',
    icon: WandSparkles
  },
  {
    type: 'condition',
    label: '条件分支',
    description: '按规则、阈值或模型判断结果分流到不同路径。',
    group: '逻辑控制',
    accent: '#f97316',
    icon: GitBranch
  },
  {
    type: 'code',
    label: '代码脚本',
    description: '执行受控脚本，完成数据转换、计算和格式化。',
    group: '逻辑控制',
    accent: '#ef4444',
    icon: Code2
  },
  {
    type: 'http',
    label: '接口请求',
    description: '请求外部接口，读取系统数据或写入业务系统。',
    group: '系统集成',
    accent: '#0284c7',
    icon: Globe2
  },
  {
    type: 'email',
    label: '邮件通知',
    description: '发送邮件、通知或审批提醒。',
    group: '输出通知',
    accent: '#16a34a',
    icon: Mail
  },
  {
    type: 'output',
    label: '结果输出',
    description: '汇总前序节点结果，返回给用户或写入下游。',
    group: '输出通知',
    accent: '#10b981',
    icon: MessageSquareText
  }
]

export function getWorkflowPlugin(type: WorkflowNodeType) {
  return workflowPlugins.find((plugin) => plugin.type === type) ?? workflowPlugins[0]
}
