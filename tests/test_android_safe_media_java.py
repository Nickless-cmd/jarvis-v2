"""Exercise the exact Android transport core over real loopback HTTP."""
import shutil
import subprocess
from pathlib import Path

import pytest


def test_java_transport_rejects_cross_origin_redirect_and_supports_normal_file(tmp_path):
    if not shutil.which('javac') or not shutil.which('java'):
        pytest.skip('JDK unavailable')
    source = Path('apps/mobile/android/app/src/main/java/dk/srvlab/jarvis/mobile/SafeMediaDownload.java')
    harness = tmp_path / 'Harness.java'
    harness.write_text(r'''
import com.sun.net.httpserver.HttpServer;
import java.io.File;
import java.net.InetSocketAddress;
import java.nio.file.Files;
import java.util.concurrent.atomic.AtomicInteger;
import dk.srvlab.jarvis.mobile.SafeMediaDownload;
public class Harness {
  public static void main(String[] args) throws Exception {
    AtomicInteger leaked = new AtomicInteger();
    HttpServer dst = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
    dst.createContext("/", e -> { leaked.incrementAndGet(); e.sendResponseHeaders(200, 0); e.close(); });
    dst.start();
    HttpServer src = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
    src.createContext("/redirect", e -> { e.getResponseHeaders().add("Location", "http://127.0.0.1:" + dst.getAddress().getPort() + "/"); e.sendResponseHeaders(302, -1); e.close(); });
    src.createContext("/ok", e -> { byte[] data = ("Bearer fixture".equals(e.getRequestHeaders().getFirst("Authorization")) ? "ok" : "wrong").getBytes(); e.sendResponseHeaders(200, data.length); e.getResponseBody().write(data); e.close(); });
    src.start();
    String base = "http://127.0.0.1:" + src.getAddress().getPort() + "/";
    try {
      try { SafeMediaDownload.download(base, base + "redirect", "fixture", 1024, new File(args[0])); throw new AssertionError("redirect accepted"); }
      catch (IllegalStateException expected) { }
      if (leaked.get() != 0) throw new AssertionError("redirect followed");
      File file = SafeMediaDownload.download(base, base + "ok", "fixture", 1024, new File(args[0]), ".jpg");
      if (!file.getName().endsWith(".jpg")) throw new AssertionError("extension lost");
      try { SafeMediaDownload.download(base, base + "ok", "fixture", 1024, new File(args[0]), "../escape"); throw new AssertionError("invalid suffix accepted"); }
      catch (IllegalArgumentException expected) { }
      if (!Files.readString(file.toPath()).equals("ok")) throw new AssertionError("body or auth mismatch");
      file.delete();
      if (new File(args[0]).list().length != 0) throw new AssertionError("partial file retained");
    } finally { src.stop(0); dst.stop(0); }
  }
}
''')
    subprocess.run(['javac', '-d', str(tmp_path), str(source), str(harness)], check=True, capture_output=True, timeout=30)
    subprocess.run(['java', '-cp', str(tmp_path), 'Harness', str(tmp_path / 'files')], check=True, capture_output=True, timeout=15)
