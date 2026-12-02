import { useEffect, useState } from "react";
import { api, type Profile } from "../api";
import { Badge, useToast } from "../ui";

type Form = Omit<Profile, "id">;
const EMPTY: Form = { name: "", sender_name: "", sender_role: "", company_or_self: "", offer: "", icp: "", exclusions: "", tone: "warm", signature: "" };

export default function Profiles() {
  const toast = useToast();
  const [profiles, setProfiles] = useState<Profile[] | null>(null);
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [form, setForm] = useState<Form>(EMPTY);
  const [saving, setSaving] = useState(false);

  const load = () => api.profiles().then(setProfiles).catch((e) => toast("error", e.message));
  useEffect(() => { load(); }, []);

  function startEdit(p: Profile | null) {
    if (p) { const { id, ...rest } = p; setForm(rest); setEditing(id); }
    else { setForm(EMPTY); setEditing("new"); }
  }

  async function save() {
    setSaving(true);
    try {
      if (editing === "new") await api.createProfile(form);
      else if (typeof editing === "number") await api.updateProfile(editing, form);
      toast("success", "Profile saved");
      setEditing(null);
      load();
    } catch (e: any) { toast("error", e.message); }
    setSaving(false);
  }

  const field = (k: keyof Form, label: string, area = false, ph = "") => (
    <div>
      <label className="label">{label}</label>
      {area ? <textarea className="input min-h-20" value={form[k]} placeholder={ph} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
        : <input className="input" value={form[k]} placeholder={ph} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />}
    </div>
  );

  return (
    <div>
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Sender profiles</h1>
          <p className="text-sm text-slate-500 mt-1">Who you are, what you offer, and who you want to reach. Every relevance judgement and draft reads this.</p>
        </div>
        <button className="btn-primary" onClick={() => startEdit(null)}>+ New profile</button>
      </div>

      {editing !== null && (
        <div className="card p-6 mt-6 space-y-4">
          <div className="font-medium text-slate-900">{editing === "new" ? "New profile" : "Edit profile"}</div>
          <div className="grid sm:grid-cols-2 gap-4">
            {field("name", "Profile name", false, "e.g. Fieldnote (SaaS)")}
            {field("sender_name", "Your name")}
            {field("sender_role", "Your role")}
            {field("company_or_self", "Company (or 'Self')")}
          </div>
          {field("offer", "What you offer", true, "One or two sentences on the product / what you're asking for")}
          {field("icp", "Who you want to reach (ICP)", true)}
          {field("exclusions", "Never contact (competitors, exclusions)", true)}
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className="label">Tone</label>
              <select className="input" value={form.tone} onChange={(e) => setForm({ ...form, tone: e.target.value as Form["tone"] })}>
                <option value="warm">Warm</option><option value="direct">Direct</option><option value="formal">Formal</option>
              </select>
            </div>
            {field("signature", "Signature", true)}
          </div>
          <div className="flex gap-2 justify-end">
            <button className="btn-ghost" onClick={() => setEditing(null)}>Cancel</button>
            <button className="btn-primary" disabled={saving || !form.name || !form.sender_name} onClick={save}>{saving ? "Saving…" : "Save profile"}</button>
          </div>
        </div>
      )}

      <div className="grid md:grid-cols-2 gap-4 mt-6">
        {profiles === null && [0, 1].map((i) => <div key={i} className="card p-5"><div className="skeleton h-32" /></div>)}
        {profiles?.length === 0 && <div className="text-sm text-slate-500">No profiles yet — create one to start.</div>}
        {profiles?.map((p) => (
          <div key={p.id} className="card p-5">
            <div className="flex items-start justify-between">
              <div>
                <div className="font-medium text-slate-900">{p.name}</div>
                <div className="text-sm text-slate-500">{p.sender_name} · {p.sender_role}</div>
              </div>
              <div className="flex items-center gap-2"><Badge>{p.tone}</Badge><button className="btn-ghost !py-1" onClick={() => startEdit(p)}>Edit</button></div>
            </div>
            <dl className="mt-3 space-y-1.5 text-sm">
              <div><dt className="inline text-slate-500">Offer: </dt><dd className="inline">{p.offer}</dd></div>
              <div><dt className="inline text-slate-500">ICP: </dt><dd className="inline">{p.icp}</dd></div>
              {p.exclusions && <div><dt className="inline text-slate-500">Exclusions: </dt><dd className="inline">{p.exclusions}</dd></div>}
            </dl>
          </div>
        ))}
      </div>
    </div>
  );
}
