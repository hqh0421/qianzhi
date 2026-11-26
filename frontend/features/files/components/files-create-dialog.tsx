import { X } from 'lucide-react'

type Props = {
  creating: boolean
  kind: 'file' | 'folder' | null
  name: string
  onClose: () => void
  onNameChange: (value: string) => void
  onScopeChange: (value: 'team' | 'personal') => void
  onSubmit: () => void
  scope: 'team' | 'personal'
}

export function FilesCreateDialog({
  creating,
  kind,
  name,
  onClose,
  onNameChange,
  onScopeChange,
  onSubmit,
  scope,
}: Props) {
  if (!kind) return null

  return (
    <div className="filesCreateOverlay" onMouseDown={() => !creating && onClose()}>
      <section className="filesCreateModal" role="dialog" aria-modal="true" onMouseDown={event => event.stopPropagation()}>
        <div className="filesCreateHeader">
          <div><h2>新建{kind === 'folder' ? '文件夹' : '文件'}</h2><p>选择归属后，资源会按工作区权限规则管理。</p></div>
          <button onClick={onClose} disabled={creating} type="button"><X size={17} /></button>
        </div>
        <label className="filesCreateField"><span>名称</span><input autoFocus placeholder={kind === 'folder' ? '例如：项目资料' : '例如：notes.txt'} value={name} onChange={event => onNameChange(event.target.value)} /></label>
        <fieldset className="filesCreateScope">
          <legend>资源归属</legend>
          <label className={scope === 'team' ? 'active' : ''}><input checked={scope === 'team'} name="file-scope" type="radio" onChange={() => onScopeChange('team')} /><span>工作区团队共享</span><small>管理员与所有者可删除</small></label>
          <label className={scope === 'personal' ? 'active' : ''}><input checked={scope === 'personal'} name="file-scope" type="radio" onChange={() => onScopeChange('personal')} /><span>个人归属</span><small>按创建者标记，不改变当前访问范围。</small></label>
        </fieldset>
        <div className="filesCreateActions"><button className="filesChip" disabled={creating} onClick={onClose} type="button">取消</button><button className="filesChip filesChipPrimary" disabled={creating || !name.trim()} onClick={onSubmit} type="button">{creating ? '创建中...' : '创建'}</button></div>
      </section>
    </div>
  )
}
