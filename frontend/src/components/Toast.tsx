import { CheckCircle2, AlertCircle, X } from "lucide-react";

export interface ToastItem {
  id: number;
  message: string;
  tone: "success" | "error";
}

export function ToastContainer({
  toasts,
  onDismiss,
}: {
  toasts: ToastItem[];
  onDismiss: (id: number) => void;
}) {
  if (toasts.length === 0) return null;
  return (
    <div
      className="fixed right-5 bottom-5 z-50 flex flex-col gap-2 max-w-sm w-full pointer-events-none"
      aria-live="polite"
    >
      {toasts.map((toast) => (
        <div
          key={toast.id}
          className={`pointer-events-auto flex items-start gap-2.5 rounded-[8px] border px-3.5 py-2.5 text-[13px] shadow-[0_8px_24px_rgba(24,24,27,0.10)] ${
            toast.tone === "success"
              ? "bg-white border-[#BBF7D0] text-[#18181B]"
              : "bg-[#FEF2F2] border-[#FECACA] text-[#991B1B]"
          }`}
        >
          {toast.tone === "success" ? (
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#166534] mt-0.5" />
          ) : (
            <AlertCircle className="h-4 w-4 shrink-0 text-[#991B1B] mt-0.5" />
          )}
          <span className="flex-1 leading-5">{toast.message}</span>
          <button
            type="button"
            onClick={() => onDismiss(toast.id)}
            className="text-[#71717A] hover:text-[#18181B] p-0.5 cursor-pointer"
            aria-label="Dismiss notification"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      ))}
    </div>
  );
}
