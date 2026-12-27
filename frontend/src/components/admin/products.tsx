"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Star, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";
import { api, ApiError } from "@/lib/api";
import { money } from "@/lib/format";
import { useStore } from "@/lib/hooks";
import { TYPE_LABEL } from "@/lib/status";
import type { AdminProduct, Category, Color, ProductImage, Size } from "@/lib/types";
import { useToast } from "../providers";
import { Photo, Status, Swatch } from "../shared";
import { Badge, Button, ButtonLink, Card, Check, cx, Dialog, Empty, inputClass, Load, Notice, PageHeader, SelectField, Table, TextArea, TextField } from "../ui";
import { FilterBar, ListTable, useCan, useList } from "./common";

const useCategories = () => useQuery({ queryKey: ["categories"], queryFn: () => api<Category[]>("admin/categories") });
const useColors = () => useQuery({ queryKey: ["colors"], queryFn: () => api<Color[]>("admin/colors") });
const useSizes = () => useQuery({ queryKey: ["sizes"], queryFn: () => api<Size[]>("admin/sizes") });

export function Products() {
  const can = useCan();
  const { currency } = useStore();
  const list = useList<AdminProduct>("products", "admin/products");
  const categories = useCategories();
  return (
    <>
      <PageHeader title="Products" actions={can("products.manage") && <ButtonLink href="/admin/products/new">Add product</ButtonLink>} />
      <FilterBar list={list} search="Search by name or SKU" selects={{
        status: { label: "Status", options: ["draft", "active", "archived"] }, type: { label: "Type", options: [["ready_made", "Ready-made"], ["made_to_order", "Made-to-order"]] },
        category: { label: "Category", options: (categories.data ?? []).map((c) => [c.id, c.name] as const) },
      }} />
      <ListTable list={list} name="Products" empty="No products yet" head={["Product", "Type", "Price", "Stock", "Status"]} row={(p) => (
        <>
          <td><Link href={`/admin/products/${p.id}`} className="flex items-center gap-3"><Photo image={p.images[0]} alt="" className="h-14 w-11 shrink-0 rounded-lg" /><span><span className="block font-semibold underline-offset-4 hover:underline">{p.name}</span><span className="text-ink-soft">{p.category_name}</span></span></Link></td>
          <td>{TYPE_LABEL[p.product_type]}</td><td>{money(p.price, currency)}</td>
          <td>{p.product_type === "ready_made" ? p.variants.reduce((n, v) => n + v.quantity, 0) : "–"}</td><td><Status value={p.status} /></td>
        </>
      )} />
    </>
  );
}

export function ProductEditor() {
  const { id } = useParams<{ id?: string }>();
  const query = useQuery({ queryKey: ["product-edit", id], queryFn: () => api<AdminProduct>(`admin/products/${id}`), enabled: Boolean(id) });
  if (!id) return <Editor />;
  return <Load query={query}>{(p) => <Editor key={p.id} product={p} />}</Load>;
}

function Editor({ product: p }: { product?: AdminProduct }) {
  const can = useCan()("products.manage");
  const categories = useCategories();
  const router = useRouter();
  const queries = useQueryClient();
  const toast = useToast();
  const [type, setType] = useState(p?.product_type ?? "ready_made");
  const store = (next: AdminProduct) => { queries.setQueryData(["product-edit", next.id], next); queries.invalidateQueries({ queryKey: ["products"] }); };
  const save = useMutation({
    mutationFn: (body: object) => api<AdminProduct>(p ? `admin/products/${p.id}` : "admin/products", { method: p ? "PATCH" : "POST", body }),
    onSuccess: (next) => { store(next); toast(p ? "Product saved" : "Draft created. Add colors, sizes and photos next."); if (!p) router.replace(`/admin/products/${next.id}`); },
  });
  const status = useMutation({
    mutationFn: (value: string) => api<AdminProduct>(`admin/products/${p!.id}`, { method: "PATCH", body: { status: value } }),
    onSuccess: (next) => { store(next); toast(next.status === "active" ? "Published" : next.status === "archived" ? "Archived" : "Moved to drafts"); }, onError: (e) => toast(e.message, "bad"),
  });
  const remove = useMutation({
    mutationFn: () => api(`admin/products/${p!.id}`, { method: "DELETE" }),
    onSuccess: () => { queries.invalidateQueries({ queryKey: ["products"] }); toast("Draft deleted"); router.replace("/admin/products"); }, onError: (e) => toast(e.message, "bad"),
  });
  const error = save.error instanceof ApiError ? save.error : null;
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const v = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    save.mutate({ name: v.name, description: v.description, category_id: v.category_id, product_type: type, price: v.price, cost_price: v.cost_price || null, production_days: v.production_days || null, tryon_type: v.tryon_type || null, is_featured: v.is_featured === "on" });
  };
  return (
    <>
      <PageHeader title={p?.name ?? "New product"} crumbs={[{ label: "Products", href: "/admin/products" }]} actions={p && can && (
        <>
          {p.status !== "active" && <Button busy={status.isPending} onClick={() => status.mutate("active")}>Publish</Button>}
          {p.status === "active" && <Button variant="secondary" busy={status.isPending} onClick={() => status.mutate("draft")}>Unpublish</Button>}
          {p.status !== "archived" && <Button variant="secondary" disabled={status.isPending} onClick={() => status.mutate("archived")}>Archive</Button>}
          {p.status === "draft" && <Button variant="danger" busy={remove.isPending} onClick={() => remove.mutate()}>Delete draft</Button>}
        </>
      )} />
      {p && <div className="-mt-5 mb-6"><Status value={p.status} /></div>}
      <div className="grid items-start gap-6 xl:grid-cols-2">
        <Card>
          <form noValidate onSubmit={submit}>
            <fieldset disabled={!can} className="grid gap-5 sm:grid-cols-2">
              {error && <div className="sm:col-span-2"><Notice tone="bad">{error.message}</Notice></div>}
              <TextField wrap="sm:col-span-2" label="Name" name="name" maxLength={160} defaultValue={p?.name} error={error?.field("name")} />
              <TextArea wrap="sm:col-span-2" label="Description" name="description" rows={5} defaultValue={p?.description} error={error?.field("description")} />
              <SelectField label="Category" name="category_id" key={categories.data ? "ready" : "wait"} defaultValue={p?.category_id ?? ""} error={error?.field("category_id")}><option value="" disabled>Choose</option>{categories.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</SelectField>
              <SelectField label="Type" value={type} onChange={(e) => setType(e.target.value as typeof type)} error={error?.field("product_type")}><option value="ready_made">Ready-made</option><option value="made_to_order">Made-to-order</option></SelectField>
              <TextField label="Price" name="price" type="number" min={0} step="0.01" defaultValue={p?.price} error={error?.field("price")} />
              <TextField label="Cost (staff only)" name="cost_price" type="number" min={0} step="0.01" defaultValue={p?.cost_price ?? ""} hint="Used for inventory value." error={error?.field("cost_price")} />
              <SelectField label="Virtual try-on" name="tryon_type" defaultValue={p?.tryon_type ?? ""} hint="Which part of the body the garment covers."><option value="">Not available</option><option value="upper">Upper body</option><option value="lower">Lower body</option><option value="overall">Full body, such as a dress</option></SelectField>
              {type === "made_to_order" && <TextField label="Days to make" name="production_days" type="number" min={1} max={365} defaultValue={p?.production_days ?? ""} error={error?.field("production_days")} />}
              <div className="sm:col-span-2"><Check name="is_featured" defaultChecked={p?.is_featured} label="Feature on the home page and dashboards" /></div>
              {can && <div className="sm:col-span-2"><Button type="submit" busy={save.isPending}>{p ? "Save changes" : "Create draft"}</Button></div>}
            </fieldset>
          </form>
        </Card>
        {p ? <div className="space-y-6"><Images product={p} can={can} onChange={store} /><Variants product={p} can={can} onChange={store} /></div>
          : <Card><h2 className="text-2xl">Next steps</h2><p className="mt-2 text-ink-soft">After you create the draft, add its colors, sizes and photos here. Then publish it.</p></Card>}
      </div>
    </>
  );
}

function Images({ product: p, can, onChange }: { product: AdminProduct; can: boolean; onChange: (p: AdminProduct) => void }) {
  const file = useRef<HTMLInputElement>(null);
  const toast = useToast();
  const queries = useQueryClient();
  const refresh = () => queries.invalidateQueries({ queryKey: ["product-edit", p.id] });
  const upload = useMutation({
    mutationFn: async (files: File[]) => {
      for (const image of files) {
        const body = new FormData();
        body.set("image", image);
        onChange(await api<AdminProduct>(`admin/products/${p.id}/images`, { method: "POST", body }));
      }
    }, onError: (e) => toast(e.message, "bad"),
  });
  const edit = useMutation({ mutationFn: ({ id, ...body }: Partial<ProductImage> & { id: string }) => api(`admin/product-images/${id}`, { method: "PATCH", body }), onSuccess: refresh, onError: (e) => toast(e.message, "bad") });
  const remove = useMutation({ mutationFn: (id: string) => api(`admin/product-images/${id}`, { method: "DELETE" }), onSuccess: refresh, onError: (e) => toast(e.message, "bad") });
  const colors = [...new Map(p.variants.map((v) => [v.color.id, v.color])).values()];
  return (
    <Card>
      <div className="mb-1 flex items-center justify-between gap-3"><h2 className="text-2xl">Photos</h2>{can && <Button size="sm" variant="secondary" busy={upload.isPending} onClick={() => file.current?.click()}>Add photos</Button>}</div>
      <p className="mb-5 text-sm text-ink-soft">For try-on, mark one clean photo per color as the try-on garment: the garment alone, facing front, on a plain background.</p>
      <input ref={file} type="file" multiple accept="image/jpeg,image/png,image/webp" className="sr-only" aria-label="Product photos" onChange={(e) => { const files = Array.from(e.target.files ?? []); if (files.length) upload.mutate(files); e.target.value = ""; }} />
      {p.images.length === 0 ? <Empty title="No photos yet" /> : (
        <ul className="grid gap-5 sm:grid-cols-2">{p.images.map((i) => (
          <li key={i.id} className="space-y-3">
            <div className="relative"><Photo image={i} alt={i.alt_text} className="aspect-[3/4] rounded-xl" />{i.is_primary && <span className="absolute left-2 top-2"><Badge>Main photo</Badge></span>}</div>
            {can && <>
              <select aria-label="Color shown" className={cx(inputClass, "text-sm")} value={i.color_id ?? ""} onChange={(e) => edit.mutate({ id: i.id, color_id: e.target.value || null })}><option value="">Any color</option>{colors.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
              <Check className="text-sm" checked={i.is_garment} disabled={edit.isPending} onChange={(e) => edit.mutate({ id: i.id, is_garment: e.target.checked })} label="Try-on garment" />
              <div className="flex gap-1">{!i.is_primary && <Button size="sm" variant="quiet" onClick={() => edit.mutate({ id: i.id, is_primary: true })}><Star className="size-4" aria-hidden />Make main</Button>}<Button size="sm" variant="quiet" aria-label="Delete photo" disabled={remove.isPending} onClick={() => remove.mutate(i.id)}><Trash2 className="size-4" aria-hidden />Delete</Button></div>
            </>}
          </li>
        ))}</ul>
      )}
    </Card>
  );
}

function Variants({ product: p, can, onChange }: { product: AdminProduct; can: boolean; onChange: (p: AdminProduct) => void }) {
  const [open, setOpen] = useState(false);
  const colors = useColors(), sizes = useSizes();
  const toast = useToast();
  const queries = useQueryClient();
  const add = useMutation({
    mutationFn: (body: object) => api<AdminProduct>(`admin/products/${p.id}/variants`, { method: "POST", body }),
    onSuccess: (next) => { onChange(next); queries.invalidateQueries({ queryKey: ["stock"] }); setOpen(false); toast("Colors and sizes added"); },
  });
  const toggle = useMutation({ mutationFn: (v: { id: string; is_active: boolean }) => api(`admin/variants/${v.id}`, { method: "PATCH", body: { is_active: v.is_active } }), onSuccess: () => queries.invalidateQueries({ queryKey: ["product-edit", p.id] }), onError: (e) => toast(e.message, "bad") });
  return (
    <Card>
      <div className="mb-5 flex items-center justify-between gap-3"><h2 className="text-2xl">Colors and sizes</h2>{can && <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>Add</Button>}</div>
      {p.variants.length === 0 ? <Empty title="No colors or sizes yet" /> : (
        <Table label="Colors and sizes" head={["Color", "Size", "SKU", ...(p.product_type === "ready_made" ? ["Stock"] : []), "Offered"]}>
          {p.variants.map((v) => <tr key={v.id}><td><span className="flex items-center gap-2"><Swatch color={v.color} />{v.color.name}</span></td><td>{v.size.name}</td><td className="text-ink-soft">{v.sku}</td>{p.product_type === "ready_made" && <td>{v.quantity}</td>}<td><input type="checkbox" className="size-5 accent-mocha-dark" aria-label={`Offer ${v.color.name}, ${v.size.name}`} checked={v.is_active} disabled={!can || toggle.isPending} onChange={(e) => toggle.mutate({ id: v.id, is_active: e.target.checked })} /></td></tr>)}
        </Table>
      )}
      <Dialog title="Add colors and sizes" open={open} onClose={() => setOpen(false)}>
        <form onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); add.mutate({ color_ids: f.getAll("color"), size_ids: f.getAll("size") }); }} className="space-y-6">
          {add.error && <Notice tone="bad">Choose at least one color and one size.</Notice>}
          <p className="text-sm text-ink-soft">Every combination you choose is added. Existing ones are kept. Manage the lists under <Link href="/admin/categories" className="underline">Categories</Link>.</p>
          <fieldset><legend className="mb-3 font-semibold">Colors</legend><div className="grid grid-cols-2 gap-3">{colors.data?.map((c) => <Check key={c.id} name="color" value={c.id} label={<span className="flex items-center gap-2"><Swatch color={c} />{c.name}</span>} />)}</div></fieldset>
          <fieldset><legend className="mb-3 font-semibold">Sizes</legend><div className="grid grid-cols-4 gap-3">{sizes.data?.map((s) => <Check key={s.id} name="size" value={s.id} label={s.name} />)}</div></fieldset>
          <Button type="submit" busy={add.isPending}>Add</Button>
        </form>
      </Dialog>
    </Card>
  );
}

// ---------- categories, colors, sizes ----------
type Row = { id: string; name: string } & Record<string, unknown>;
const LISTS = {
  categories: { title: "Categories", one: "category", fields: [["name", "Name"], ["description", "Description"], ["sort_order", "Position"]], head: ["Name", "Products", "Shown"] },
  colors: { title: "Colors", one: "color", fields: [["name", "Name"], ["hex", "Color"]], head: ["Name", "HEX"] },
  sizes: { title: "Sizes", one: "size", fields: [["name", "Name"], ["sort_order", "Position"]], head: ["Name", "Position"] },
} as const;

export function CategoryManagement() {
  return (
    <>
      <PageHeader title="Categories">The lists that products are built from. Position decides the order in filters.</PageHeader>
      <div className="grid items-start gap-6 xl:grid-cols-2"><Editable kind="categories" /><div className="space-y-6"><Editable kind="colors" /><Editable kind="sizes" /></div></div>
    </>
  );
}

function Editable({ kind }: { kind: keyof typeof LISTS }) {
  const { title, one, fields, head } = LISTS[kind];
  const can = useCan()("products.manage");
  const toast = useToast();
  const queries = useQueryClient();
  const [editing, setEditing] = useState<Row | "new" | null>(null);
  const query = useQuery({ queryKey: [kind], queryFn: () => api<Row[]>(`admin/${kind}`) });
  const refresh = () => queries.invalidateQueries({ queryKey: [kind] });
  const save = useMutation({
    mutationFn: (body: object) => editing === "new" ? api(`admin/${kind}`, { method: "POST", body }) : api(`admin/${kind}/${(editing as Row).id}`, { method: "PATCH", body }),
    onSuccess: () => { toast("Saved"); setEditing(null); return refresh(); },
  });
  const remove = useMutation({ mutationFn: (id: string) => api(`admin/${kind}/${id}`, { method: "DELETE" }), onSuccess: () => { toast("Deleted"); return refresh(); }, onError: (e) => toast(e.message, "bad") });
  const error = save.error instanceof ApiError ? save.error : null;
  const row = editing && editing !== "new" ? editing : null;
  return (
    <Card>
      <div className="mb-5 flex items-center justify-between"><h2 className="text-2xl">{title}</h2>{can && <Button size="sm" variant="secondary" onClick={() => { save.reset(); setEditing("new"); }}>Add {one}</Button>}</div>
      <Load query={query}>{(rows) => rows.length === 0 ? <Empty title={`No ${kind} yet`} /> : (
        <Table label={title} head={[...head, ""]}>{rows.map((r) => (
          <tr key={r.id}>
            <td className="font-semibold">{r.name}</td>
            {kind === "categories" && <><td>{String(r.product_count)}</td><td>{r.is_active ? "Yes" : "Hidden"}</td></>}
            {kind === "colors" && <td><span className="flex items-center gap-2"><Swatch color={{ name: r.name, hex: String(r.hex) }} />{String(r.hex)}</span></td>}
            {kind === "sizes" && <td>{String(r.sort_order)}</td>}
            <td className="text-right">{can && <><Button size="sm" variant="quiet" aria-label={`Edit ${r.name}`} onClick={() => { save.reset(); setEditing(r); }}>Edit</Button><Button size="sm" variant="quiet" aria-label={`Delete ${r.name}`} disabled={remove.isPending} onClick={() => remove.mutate(r.id)}>Delete</Button></>}</td>
          </tr>
        ))}</Table>
      )}</Load>
      <Dialog title={row ? `Edit ${row.name}` : `Add ${one}`} open={editing !== null} onClose={() => setEditing(null)}>
        <form noValidate className="space-y-5" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); save.mutate({ ...Object.fromEntries(f), ...(kind === "categories" && { is_active: f.get("is_active") === "on" }) }); }}>
          {error && !fields.some(([name]) => error.field(name)) && <Notice tone="bad">{error.message}</Notice>}
          {fields.map(([name, text]) => <TextField key={name} label={text} name={name} type={name === "hex" ? "color" : name === "sort_order" ? "number" : "text"} className={name === "hex" ? "h-14 p-1.5" : undefined} defaultValue={String(row?.[name] ?? (name === "hex" ? "#A48374" : name === "sort_order" ? 0 : ""))} error={error?.field(name)} />)}
          {kind === "categories" && <Check name="is_active" defaultChecked={row ? Boolean(row.is_active) : true} label="Show in the store" />}
          <Button type="submit" busy={save.isPending}>Save</Button>
        </form>
      </Dialog>
    </Card>
  );
}
