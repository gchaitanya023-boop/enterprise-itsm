import { Bell as BellIcon } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api'
import { when } from '../incident'

type Item = {
  id: number
  incident_id: number
  message: string
  read_at: string | null
  created_at: string
}

const CHECK_EVERY = 30_000 // milliseconds

export default function Bell() {
  const navigate = useNavigate()
  const box = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [unread, setUnread] = useState(0)
  const [items, setItems] = useState<Item[]>([])

  const load = useCallback(async () => {
    try {
      const { data } = await api.get<{ unread: number; items: Item[] }>('/notifications')
      setUnread(data.unread)
      setItems(data.items)
    } catch {
      // Not worth interrupting anyone. It tries again in 30 seconds.
    }
  }, [])

  useEffect(() => {
    void load()
    const timer = setInterval(() => void load(), CHECK_EVERY)
    return () => clearInterval(timer)
  }, [load])

  useEffect(() => {
    if (!open) return
    function closeOutside(event: MouseEvent) {
      if (!box.current?.contains(event.target as Node)) setOpen(false)
    }
    function closeOnEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', closeOutside)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('mousedown', closeOutside)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [open])

  async function markRead(path: string) {
    try {
      await api.post(path)
    } catch {
      // It simply stays unread.
    }
    await load()
  }

  function show(item: Item) {
    setOpen(false)
    if (!item.read_at) void markRead(`/notifications/${item.id}/read`)
    void navigate(`/incidents/${item.incident_id}`)
  }

  return (
    <div ref={box} className="relative">
      <button
        aria-label={unread ? `Notifications, ${unread} unread` : 'Notifications'}
        aria-expanded={open}
        onClick={() => {
          setOpen(!open)
          if (!open) void load()
        }}
        className="relative block rounded-full border border-line p-2.5 hover:bg-white"
      >
        <BellIcon size={18} aria-hidden="true" />
        {unread > 0 && (
          <span className="absolute -top-2 -right-2 min-w-5 rounded-full bg-danger px-1 text-center text-xs leading-5 font-semibold text-white">
            {unread > 99 ? '99+' : unread}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-10 mt-2 w-80 max-w-[85vw] border border-line bg-white shadow-lg">
          <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
            <h2>Notifications</h2>
            {unread > 0 && (
              <button
                onClick={() => void markRead('/notifications/read-all')}
                className="text-sm text-action underline underline-offset-2"
              >
                Mark all as read
              </button>
            )}
          </div>
          {items.length === 0 && <p className="p-4 text-muted">Nothing yet.</p>}
          <ul className="max-h-96 overflow-y-auto">
            {items.map((item) => (
              <li key={item.id} className="border-b border-line last:border-0">
                <button
                  onClick={() => show(item)}
                  className={`block w-full px-4 py-3 text-left hover:bg-mist ${
                    item.read_at ? 'text-muted' : 'border-l-4 border-tag font-semibold'
                  }`}
                >
                  <span className="block break-words">{item.message}</span>
                  <span className="block text-sm font-normal text-muted">
                    {when(item.created_at)}
                    {!item.read_at && <span className="sr-only">, unread</span>}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
