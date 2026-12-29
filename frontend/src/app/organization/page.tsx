"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Building2, Loader2, UserPlus } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDate } from "@/lib/format";
import { ROLE_LABELS, type Member, type Organization, type Role, type User } from "@/lib/types";
import { AppShell } from "@/components/shell";
import {
  Card,
  FieldError,
  FormError,
  Spinner,
  inputClass,
  labelClass,
  primaryButtonClass,
} from "@/components/ui";

interface CurrentOrg extends Organization {
  your_role: Role;
}

export default function OrganizationPage() {
  const { user, setUser } = useAuth();
  const [org, setOrg] = useState<CurrentOrg | null>(null);
  const [members, setMembers] = useState<Member[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [profileName, setProfileName] = useState("");
  const [profileError, setProfileError] = useState<string | undefined>();
  const [savingProfile, setSavingProfile] = useState(false);

  const [memberEmail, setMemberEmail] = useState("");
  const [memberRole, setMemberRole] = useState<Role>("analyst");
  const [memberError, setMemberError] = useState<string | undefined>();
  const [addingMember, setAddingMember] = useState(false);

  const isAdmin = org?.your_role === "org_admin" || user?.role === "org_admin";

  const load = useCallback(async () => {
    const [current, list] = await Promise.all([
      api<CurrentOrg>("/api/organizations/current"),
      api<Member[]>("/api/organizations/members"),
    ]);
    setOrg(current);
    setMembers(list);
  }, []);

  useEffect(() => {
    if (user) setProfileName(user.name);
  }, [user]);

  useEffect(() => {
    (async () => {
      try {
        await load();
      } catch (err) {
        setError(
          err instanceof ApiError
            ? err.message
            : "Organization details did not load. Refresh to try again.",
        );
      } finally {
        setLoading(false);
      }
    })();
  }, [load]);

  async function saveProfile(event: FormEvent) {
    event.preventDefault();
    setNotice(null);
    if (profileName.trim().length < 2) {
      setProfileError("Please enter your name.");
      return;
    }
    setProfileError(undefined);
    setSavingProfile(true);
    try {
      const updated = await api<User>("/api/auth/me", {
        method: "PATCH",
        body: JSON.stringify({ name: profileName.trim() }),
      });
      setUser(updated);
      setNotice("Your name was updated.");
      await load();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "We could not update your name. Please try again.",
      );
    } finally {
      setSavingProfile(false);
    }
  }

  async function addMember(event: FormEvent) {
    event.preventDefault();
    setNotice(null);
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(memberEmail.trim())) {
      setMemberError("Please enter a valid email address.");
      return;
    }
    setMemberError(undefined);
    setAddingMember(true);
    try {
      const added = await api<Member>("/api/organizations/members", {
        method: "POST",
        body: JSON.stringify({
          email: memberEmail.trim(),
          role: memberRole,
        }),
      });
      setMemberEmail("");
      setNotice(
        `${added.name} was added as ${ROLE_LABELS[added.role].toLowerCase()}.`,
      );
      await load();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "That member was not added. Check the email is registered, then retry.",
      );
    } finally {
      setAddingMember(false);
    }
  }

  return (
    <AppShell
      title="Organization"
      subtitle="Who is in this workspace, what they can do, and your own details."
    >
      {loading ? (
        <Spinner label="Loading your organization…" />
      ) : (
        <div className="space-y-6">
          <FormError message={error} />
          {notice && (
            <p
              role="status"
              className="rounded-lg border border-[var(--border)] bg-[var(--accent-soft)] px-4 py-3 text-sm text-[var(--text)]"
            >
              {notice}
            </p>
          )}

          {org && (
            <Card>
              <div className="flex flex-wrap items-center gap-4">
                <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[var(--accent-soft)] text-[var(--accent-strong)]">
                  <Building2 size={28} aria-hidden />
                </span>
                <div>
                  <h2 className="text-xl font-bold tracking-tight text-[var(--text)]">
                    {org.name}
                  </h2>
                  <p className="mt-1 text-[15px] text-[var(--muted)]">
                    Created {formatDate(org.created_at)} · Your role:{" "}
                    {ROLE_LABELS[org.your_role]}
                  </p>
                </div>
              </div>
            </Card>
          )}

          <div className="grid gap-6 xl:grid-cols-2">
            <Card title="Members">
              {members && members.length > 0 ? (
                <ul className="divide-y divide-[var(--border)]">
                  {members.map((member) => (
                    <li
                      key={member.user_id}
                      className="flex flex-wrap items-center justify-between gap-2 py-3.5 first:pt-0 last:pb-0"
                    >
                      <div className="flex min-w-0 items-center gap-3">
                        <span
                          aria-hidden
                          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--accent-soft)] text-sm font-bold text-[var(--accent-strong)]"
                        >
                          {member.name
                            .split(" ")
                            .map((part) => part[0])
                            .slice(0, 2)
                            .join("")
                            .toUpperCase()}
                        </span>
                        <div className="min-w-0">
                        <p className="truncate font-semibold text-[var(--text)]">
                          {member.name}
                          {user && member.user_id === user.id ? " (you)" : ""}
                        </p>
                        <p className="truncate text-sm text-[var(--muted)]">
                          {member.email}
                        </p>
                        </div>
                      </div>
                      <span className="rounded-full bg-[var(--surface-muted)] px-3 py-1 text-sm font-medium text-[var(--text)]">
                        {ROLE_LABELS[member.role]}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-[var(--muted)]">Nobody else is here yet. Add a teammate on the right once they have registered.</p>
              )}
            </Card>

            <div className="space-y-6">
              <Card title="Add a member">
                {isAdmin ? (
                  <form onSubmit={addMember} noValidate className="space-y-4">
                    <p className="text-[15px] leading-relaxed text-[var(--muted)]">
                      The person must register first with this email. Then you
                      can add them here. Email invites are not available yet.
                    </p>
                    <div>
                      <label htmlFor="member-email" className={labelClass}>
                        Member email
                      </label>
                      <input
                        id="member-email"
                        type="email"
                        value={memberEmail}
                        onChange={(e) => setMemberEmail(e.target.value)}
                        aria-invalid={Boolean(memberError)}
                        className={inputClass}
                        placeholder="teammate@company.com"
                      />
                      <FieldError message={memberError} />
                    </div>
                    <div>
                      <label htmlFor="member-role" className={labelClass}>
                        Role
                      </label>
                      <select
                        id="member-role"
                        value={memberRole}
                        onChange={(e) => setMemberRole(e.target.value as Role)}
                        className={inputClass}
                      >
                        <option value="analyst">
                          Analyst — can upload data and view dashboards
                        </option>
                        <option value="manager">
                          Manager — can view data and dashboards
                        </option>
                        <option value="org_admin">
                          Organization admin — full access
                        </option>
                      </select>
                    </div>
                    <button
                      type="submit"
                      disabled={addingMember}
                      className={primaryButtonClass}
                    >
                      {addingMember ? (
                        <Loader2 size={16} className="animate-spin" aria-hidden />
                      ) : (
                        <UserPlus size={16} aria-hidden />
                      )}
                      {addingMember ? "Adding…" : "Add member"}
                    </button>
                  </form>
                ) : (
                  <p className="leading-relaxed text-[var(--muted)]">
                    Only an organization admin can add members. Your role is{" "}
                    {org ? ROLE_LABELS[org.your_role].toLowerCase() : "member"}
                    , so this form is not available to you.
                  </p>
                )}
              </Card>

              <Card title="Your profile">
                <form onSubmit={saveProfile} noValidate className="space-y-4">
                  <div>
                    <label htmlFor="profile-name" className={labelClass}>
                      Your name
                    </label>
                    <input
                      id="profile-name"
                      value={profileName}
                      onChange={(e) => setProfileName(e.target.value)}
                      aria-invalid={Boolean(profileError)}
                      className={inputClass}
                    />
                    <FieldError message={profileError} />
                  </div>
                  <div>
                    <span className={labelClass}>Email</span>
                    <p className="text-[15px] text-[var(--muted)]">
                      {user?.email}
                    </p>
                  </div>
                  <button
                    type="submit"
                    disabled={savingProfile}
                    className={primaryButtonClass}
                  >
                    {savingProfile && (
                      <Loader2 size={16} className="animate-spin" aria-hidden />
                    )}
                    {savingProfile ? "Saving…" : "Save name"}
                  </button>
                </form>
              </Card>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}
