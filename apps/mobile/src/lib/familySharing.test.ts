import { sharingLabel, revokeReceiptLabel } from "./familySharing"

it("privat viser ingen modtagere", () => {
  expect(sharingLabel({ visibility: "private", recipients: [], expires_at: null }))
    .toBe("Privat — kun dig")
})
it("delt viser kun navngivne med udloeb", () => {
  const s = sharingLabel({ visibility: "shared", expires_at: null,
    recipients: [{ user_id: "bjoern", expires_at: "2027-01-28T00:00:00Z" }] })
  expect(s).toContain("bjoern"); expect(s).toContain("2027-01-28")
})
it("gaest udloebet vises lukket", () => {
  const s = sharingLabel({ visibility: "guest", expires_at: null,
    recipients: [{ user_id: "gaest1", expires_at: "2026-01-01T00:00:00Z" }] },
    new Date("2026-12-29T00:00:00Z"))
  expect(s).toContain("lukket")
})
it("kvittering navngiver already_seen, ko og not_registered flader", () => {
  const s = revokeReceiptLabel({ status: "revoked", already_seen_count: 2,
    surfaces: { cache: "not_registered", offline_queue: "not_registered" } }, 1)
  expect(s).toContain("2 havde allerede set"); expect(s).toContain("1 fjernet")
  expect(s).toContain("not_registered")
})

it("B stadig synlig efter A udloeber", () => {
  const s = sharingLabel({ visibility: "shared", expires_at: null, recipients: [
    { user_id: "a", expires_at: "2026-01-01T00:00:00Z" },
    { user_id: "b", expires_at: "2027-01-01T00:00:00Z" }] },
    new Date("2026-12-29T00:00:00Z"))
  expect(s).toContain("b"); expect(s).not.toContain("lukket")
})
