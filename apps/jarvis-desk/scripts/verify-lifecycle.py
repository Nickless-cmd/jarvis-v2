"""Measure intermediate frames in the real renderer (requires running Vite)."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:5174")
    parser.add_argument("--output", default="/tmp/jarvis-lifecycle-visual")
    args = parser.parse_args()
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1100, "height": 1100})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(args.url + "/src/harness/lifecycle-audit.html")
        page.wait_for_load_state("networkidle")
        page.wait_for_function("!!window.lifecycleAudit")
        page.evaluate("""() => {
          window.roundAnimations = [];
          document.addEventListener('animationstart', event => {
            if (event.animationName === 'rv-round-enter')
              window.roundAnimations.push(event.target.dataset.roundId);
          });
        }""")

        def send(event):
            page.evaluate("event => window.lifecycleAudit.dispatch(event)", event)

        def system(kind, **payload):
            send({"type": "system_event", "kind": kind, "payload": {"run_id": "audit", **payload}})

        def tool(index, tid):
            send({"type": "content_block_start", "index": index, "content_block": {
                "type": "tool_use", "id": tid, "name": "bash", "input": {"command": "printf audit"}}})

        send({"type": "message_start", "message": {"id": "audit", "model": "fixture",
             "provider": "fixture", "lane": "chat", "session_id": "fixture",
             "usage": {"input_tokens": 0, "output_tokens": 0}}})
        tool(0, "a")
        page.evaluate("window.firstRound = document.querySelector('#code [data-round-id=a]')")
        opacity = page.evaluate("""async () => {
          const values = [];
          for (let i = 0; i < 18; i++) {
            await new Promise(requestAnimationFrame);
            values.push(Number(getComputedStyle(window.firstRound).opacity));
          }
          return values;
        }""")
        assert any(0 < value < 1 for value in opacity), opacity
        assert opacity[-1] > opacity[0], opacity
        # The first toggle closes the default live overview; the second opens history.
        page.locator("#chat .rv-tur").click()
        page.locator("#chat .rv-tur").click()
        assert page.locator("#chat .rv-arbejdsrunde[data-round-id=a]").count() == 1
        page.evaluate("window.chatFirstRound = document.querySelector('#chat .rv-arbejdsrunde[data-round-id=a]')")
        system("tool_result", tool_use_id="a", status="ok", result="ok")
        system("round_complete", tool_use_ids=["a"])
        assert page.locator("#code [data-round-id=a]").get_attribute("data-aktiv-runde") is None
        send({"type": "content_block_start", "index": 1, "content_block": {
            "type": "text", "phase": "commentary", "text": "Synthesis stays in its permanent slot."}})
        page.wait_for_function("document.querySelector('#code .rv-mellem')?.textContent.includes('permanent')")
        page.evaluate("window.synthesis = document.querySelector('#code .rv-mellem')")
        tool(2, "b")
        assert page.evaluate("window.firstRound === document.querySelector('#code [data-round-id=a]')")
        assert page.evaluate("window.synthesis === document.querySelector('#code .rv-mellem')")
        page.wait_for_function("document.querySelector('#chat .rv-mellem')?.textContent.includes('permanent')")
        assert page.evaluate("window.chatFirstRound === document.querySelector('#chat .rv-arbejdsrunde[data-round-id=a]')")
        page.screenshot(path=str(output / "active-work-rounds.png"), full_page=True)
        # Return to automatic disclosure before the terminal-delivery measurement.
        animations = page.evaluate("window.roundAnimations")
        page.reload()
        page.wait_for_function("!!window.lifecycleAudit")
        send({"type": "message_start", "message": {"id": "audit", "model": "fixture",
             "provider": "fixture", "lane": "chat", "session_id": "fixture",
             "usage": {"input_tokens": 0, "output_tokens": 0}}})
        tool(0, "a")
        system("round_complete", tool_use_ids=["a"])
        send({"type": "content_block_start", "index": 1, "content_block": {
            "type": "text", "phase": "commentary", "text": "Synthesis stays in its permanent slot."}})
        tool(2, "b")
        system("round_complete", tool_use_ids=["b"])
        send({"type": "content_block_start", "index": 3, "content_block": {
            "type": "text", "phase": "final_answer", "text": "Partial answer A."}})
        tool(4, "c")
        page.wait_for_function("document.querySelector('#code .rv-svar')?.textContent.includes('Partial answer A')")
        page.evaluate("window.outside = document.querySelector('#code .rv-historisk-runde')")
        page.wait_for_function("document.querySelector('#chat .rv-historisk-runde')")
        page.evaluate("window.chatOutside = document.querySelector('#chat .rv-historisk-runde')")
        system("round_complete", tool_use_ids=["c"])
        system("final_answer_start", content_index=5)
        assert page.locator("#chat .rv-tur").get_attribute("aria-expanded") == "true"
        send({"type": "content_block_start", "index": 5, "content_block": {
            "type": "text", "phase": "final_answer", "delivery": "terminal", "text": "Final answer streams naturally. " * 20}})
        delivery_frames = page.evaluate("""async () => {
          const frames = [];
          for (let i = 0; i < 25; i++) {
            await new Promise(requestAnimationFrame);
            frames.push({time: performance.now(),
              folded: document.querySelector('#code .rv-tur')?.getAttribute('aria-expanded') === 'false',
              visible: [...document.querySelectorAll('#code .rv-svar p')].some(p => p.textContent.startsWith('F')),
              chatFolded: document.querySelector('#chat .rv-tur')?.getAttribute('aria-expanded') === 'false',
              chatVisible: [...document.querySelectorAll('#chat .chat-flow-answer p')].some(p => p.textContent.startsWith('F'))});
          }
          return frames;
        }""")
        assert any(frame["folded"] and frame["visible"] for frame in delivery_frames)
        assert not any(frame["folded"] and not frame["visible"] for frame in delivery_frames)
        assert any(frame["chatFolded"] and frame["chatVisible"] for frame in delivery_frames)
        assert not any(frame["chatFolded"] and not frame["chatVisible"] for frame in delivery_frames)
        before_stop = page.locator("#code .rv-svar").inner_text()
        send({"type": "message_stop"})
        after_stop = page.locator("#code .rv-svar").inner_text()
        assert len(after_stop) - len(before_stop) < 100, "message_stop dumped unpaced content"
        page.wait_for_function("document.querySelector('#code .rv-historisk-runde')?.getAttribute('data-aaben') === 'false'")
        page.locator("#code .rv-tur").click()
        assert page.evaluate("window.outside === document.querySelector('#code .rv-historisk-runde')")
        assert page.locator("#code .rv-historisk-runde").get_attribute("data-aaben") == "true"
        page.wait_for_function("document.querySelector('#chat .rv-historisk-runde')?.getAttribute('data-aaben') === 'false'")
        page.wait_for_function("Number(getComputedStyle(document.querySelector('#chat .rv-historisk-runde')).opacity) < 0.05")
        page.locator("#chat .rv-tur").click()
        assert page.evaluate("window.chatOutside === document.querySelector('#chat .rv-historisk-runde')")
        assert page.locator("#chat .rv-historisk-runde").get_attribute("data-aaben") == "true"
        assert animations.count("a") == 2, animations  # one code + one revealed chat work round
        page.screenshot(path=str(output / "expanded-history.png"), full_page=True)
        assert not errors, errors
        report = {"web_build": page.evaluate("window.lifecycleAudit.web"), "entrance_opacity": opacity,
                  "round_and_synthesis_nodes_preserved": True, "chat_work_round_nodes_preserved": True, "outside_round_restored": True, "chat_outside_round_restored": True,
                  "terminal_delivery_frames": delivery_frames,
                  "entrance_animations": animations, "page_errors": errors}
        (output / "report.json").write_text(json.dumps(report, indent=2))
        print(json.dumps(report))
        browser.close()


if __name__ == "__main__":
    main()
