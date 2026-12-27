"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, ImageUp, SwitchCamera, Trash2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "@/lib/api";
import { useStore } from "@/lib/hooks";
import type { Consent } from "@/lib/types";
import { photoProblem } from "@/lib/validation";
import { Button, Card, Check, cx, Dialog, Load, Notice } from "../ui";

export type Shot = { file: File; url: string };

/** One photo from the device or the camera, with a preview that can be replaced or removed. */
export function PhotoInput({ value, onChange, label, facing, error, className }: {
  value: Shot | null; onChange: (shot: Shot | null) => void; label: string; facing: "user" | "environment"; error?: string; className?: string;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [camera, setCamera] = useState(false);
  const [problem, setProblem] = useState<string>();
  const [over, setOver] = useState(false);
  const take = (file: File | undefined) => {
    if (!file) return;
    const found = photoProblem(file);
    setProblem(found);
    if (found) return;
    if (value) URL.revokeObjectURL(value.url);
    onChange({ file, url: URL.createObjectURL(file) });
  };
  const remove = () => {
    if (value) URL.revokeObjectURL(value.url);
    onChange(null);
  };
  const message = problem ?? error;
  return (
    <div className={className}>
      <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" aria-label={label} tabIndex={-1}
        onChange={(e) => { take(e.target.files?.[0]); e.target.value = ""; }} />
      <div onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files[0]); }}
        className={cx("relative grid aspect-[3/4] w-full place-items-center overflow-hidden rounded-(--radius-card) border bg-paper", value ? "border-line" : "border-dashed border-mocha/60", over && "bg-beige")}>
        {value ? (
          // eslint-disable-next-line @next/next/no-img-element -- a local preview of the chosen file
          <img src={value.url} alt="Your photo" className="size-full object-contain" />
        ) : (
          <div className="p-6 text-center">
            <ImageUp className="mx-auto size-9 text-mocha" strokeWidth={1.4} aria-hidden />
            <p className="mt-3 font-semibold">{label}</p>
            <p className="mt-1 text-sm text-ink-soft">JPEG, PNG or WebP, up to 10 MB</p>
            <div className="mt-5 flex flex-wrap justify-center gap-2">
              <Button size="sm" onClick={() => input.current?.click()}>Choose a photo</Button>
              <Button size="sm" variant="secondary" onClick={() => setCamera(true)}><Camera className="size-4" aria-hidden />Use camera</Button>
            </div>
          </div>
        )}
      </div>
      {value && (
        <div className="mt-3 flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={() => input.current?.click()}>Replace</Button>
          <Button size="sm" variant="secondary" onClick={() => setCamera(true)}><Camera className="size-4" aria-hidden />Retake</Button>
          <Button size="sm" variant="quiet" onClick={remove}><Trash2 className="size-4" aria-hidden />Remove</Button>
        </div>
      )}
      {message && <p role="alert" className="mt-2 text-sm text-bad">{message}</p>}
      <Dialog title="Take a photo" open={camera} onClose={() => setCamera(false)}>
        <CameraView start={facing} onShot={(file) => { setCamera(false); take(file); }} />
      </Dialog>
    </div>
  );
}

const CAMERA_ERRORS: Record<string, string> = {
  NotAllowedError: "Camera access was not allowed. Allow it in your browser's site settings, or choose a photo instead.",
  NotFoundError: "No camera was found on this device. Choose a photo instead.",
  NotReadableError: "Another app is using the camera. Close it and try again.",
};

function CameraView({ start, onShot }: { start: "user" | "environment"; onShot: (file: File) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [facing, setFacing] = useState(start);
  const [error, setError] = useState<string>();
  const [ready, setReady] = useState(false);
  const [count, setCount] = useState(0);

  useEffect(() => {
    let stream: MediaStream | undefined;
    let closed = false;
    (async () => {
      try {
        if (!navigator.mediaDevices) throw new DOMException("", "NotFoundError"); // also missing on pages without HTTPS
        const found = await navigator.mediaDevices.getUserMedia({ video: { facingMode: facing, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false });
        if (closed) return found.getTracks().forEach((t) => t.stop());
        stream = found;
        if (video.current) video.current.srcObject = found;
      } catch (e) {
        if (!closed) setError(CAMERA_ERRORS[(e as Error).name] ?? "The camera could not be started. Choose a photo instead.");
      }
    })();
    return () => { closed = true; stream?.getTracks().forEach((t) => t.stop()); };
  }, [facing]);

  const shoot = useCallback(() => {
    const v = video.current;
    if (!v?.videoWidth) return;
    // Upright 3:4 crop from the middle, the same area the preview shows
    const width = Math.min(v.videoWidth, (v.videoHeight * 3) / 4);
    const height = (width * 4) / 3;
    const canvas = Object.assign(document.createElement("canvas"), { width: Math.round(width), height: Math.round(height) });
    canvas.getContext("2d")!.drawImage(v, (v.videoWidth - width) / 2, (v.videoHeight - height) / 2, width, height, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => blob && onShot(new File([blob], "camera.jpg", { type: "image/jpeg" })), "image/jpeg", 0.95);
  }, [onShot]);
  useEffect(() => {
    if (!count) return;
    const timer = setTimeout(() => { if (count === 1) shoot(); setCount(count - 1); }, 1000);
    return () => clearTimeout(timer);
  }, [count, shoot]);

  if (error) return <Notice tone="bad">{error}</Notice>;
  return (
    <>
      <div className="relative mx-auto aspect-[3/4] max-h-[60dvh] overflow-hidden rounded-xl bg-ink">
        <video ref={video} autoPlay playsInline muted onLoadedData={() => setReady(true)} className={cx("size-full object-cover", facing === "user" && "-scale-x-100")} />
        {count > 0 && <p aria-live="assertive" className="absolute inset-0 grid place-items-center font-serif text-8xl text-white">{count}</p>}
      </div>
      <div className="mt-4 flex flex-wrap justify-center gap-2">
        <Button disabled={!ready || count > 0} onClick={shoot}>Take photo</Button>
        <Button variant="secondary" disabled={!ready || count > 0} onClick={() => setCount(5)}>5-second timer</Button>
        <Button variant="quiet" aria-label="Switch camera" onClick={() => { setReady(false); setFacing(facing === "user" ? "environment" : "user"); }}><SwitchCamera className="size-5" aria-hidden /></Button>
      </div>
    </>
  );
}

export const Guide = ({ title, items }: { title: string; items: string[] }) => (
  <Card>
    <h2 className="text-2xl">{title}</h2>
    <ul className="mt-3 list-disc space-y-1.5 pl-5 text-[0.95rem] marker:text-mocha">{items.map((i) => <li key={i}>{i}</li>)}</ul>
  </Card>
);

/** Shows the page only once the customer has agreed to the current privacy policy for this purpose. */
export function ConsentGate({ purpose, title, children, points }: { purpose: Consent["purpose"]; title: string; points: string[]; children: ReactNode }) {
  const { privacy_policy_version: version } = useStore();
  const queries = useQueryClient();
  const [agreed, setAgreed] = useState(false);
  const consents = useQuery({ queryKey: ["consents"], queryFn: () => api<Consent[]>("me/consents") });
  const give = useMutation({ mutationFn: () => api("me/consents", { method: "POST", body: { purpose } }), onSuccess: () => queries.invalidateQueries({ queryKey: ["consents"] }) });
  return (
    <Load query={consents}>{(rows) => rows.some((c) => c.purpose === purpose && (!version || c.policy_version === version)) ? children : (
      <Card className="mx-auto max-w-2xl">
        <h2 className="text-3xl">{title}</h2>
        <ul className="mt-4 list-disc space-y-2 pl-5 marker:text-mocha">{points.map((p) => <li key={p}>{p}</li>)}</ul>
        <p className="mt-4 text-sm text-ink-soft">You can withdraw your consent in Account settings. Read the <Link href="/privacy" className="underline underline-offset-4">privacy policy</Link> for details.</p>
        <Check className="mt-6" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} label="I agree that my photo is processed as described above." />
        {give.error && <div className="mt-4"><Notice tone="bad">{give.error.message}</Notice></div>}
        <Button className="mt-6" disabled={!agreed} busy={give.isPending} onClick={() => give.mutate()}>Agree and continue</Button>
      </Card>
    )}</Load>
  );
}
