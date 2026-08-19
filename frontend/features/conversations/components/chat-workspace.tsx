import type { ComponentProps } from 'react'
import { ChatView } from '@/components/workspace/chat-view'

type Props = {
  chatViewProps: ComponentProps<typeof ChatView>
}

export function ChatWorkspace({ chatViewProps }: Props) {
  return (
    <div className="chatModule">
      <ChatView {...chatViewProps} />
    </div>
  )
}
