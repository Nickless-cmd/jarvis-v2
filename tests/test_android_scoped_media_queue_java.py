"""Exercise the exact Android queue with actual OkHttp calls and a loopback server."""
import glob
import os
import shutil
import subprocess
from pathlib import Path

import pytest


def test_scope_cancels_active_dns_and_queued_calls_without_network(tmp_path):
    root = os.path.expanduser('~/.gradle/caches/modules-2/files-2.1')
    patterns = ['com.squareup.okhttp3/okhttp/4.12.0/*/*.jar', 'com.squareup.okio/okio-jvm/3.4.0/*/*.jar', 'org.jetbrains.kotlin/kotlin-stdlib/1.5.31/*/*.jar']
    matches = [glob.glob(f'{root}/{p}') for p in patterns]
    if not shutil.which('javac') or not shutil.which('java') or any(not item for item in matches):
        pytest.skip('JDK or cached OkHttp runtime unavailable')
    cp = os.pathsep.join(item[0] for item in matches)
    source = Path('apps/mobile/android/app/src/main/java/dk/srvlab/jarvis/mobile/ScopedMediaQueue.java')
    harness = tmp_path / 'QueueHarness.java'
    harness.write_text(r'''
import com.sun.net.httpserver.HttpServer;
import java.io.*;
import java.net.*;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;
import okhttp3.*;
import dk.srvlab.jarvis.mobile.ScopedMediaQueue;
public class QueueHarness {
  static class Result implements ScopedMediaQueue.Completion {
    final CountDownLatch done = new CountDownLatch(1); volatile File file; volatile boolean failed;
    public void success(File f) { file=f; done.countDown(); }
    public void failure() { failed=true; done.countDown(); }
  }
  public static void main(String[] args) throws Exception {
    AtomicInteger hits = new AtomicInteger();
    CountDownLatch streamStarted = new CountDownLatch(1), streamRelease = new CountDownLatch(1);
    HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
    server.createContext("/ok", e -> { hits.incrementAndGet(); byte[] b="ok".getBytes(); e.sendResponseHeaders(200,b.length); e.getResponseBody().write(b); e.close(); });
    server.createContext("/stream", e -> { try { e.sendResponseHeaders(200, 0); e.getResponseBody().write(new byte[]{1}); e.getResponseBody().flush(); streamStarted.countDown(); streamRelease.await(5, TimeUnit.SECONDS); e.getResponseBody().write(new byte[]{2}); } catch (Exception ignored) {} finally { e.close(); } });
    server.createContext("/truncated", e -> { try { e.sendResponseHeaders(200, 20); e.getResponseBody().write(new byte[]{1,2}); } finally { e.close(); } });
    server.createContext("/redirect", e -> { e.getResponseHeaders().set("Location", "http://127.0.0.1:"+server.getAddress().getPort()+"/ok"); e.sendResponseHeaders(302, -1); e.close(); });
    server.start();
    CountDownLatch dnsStarted = new CountDownLatch(1), dnsRelease = new CountDownLatch(1);
    Dns dns = host -> { dnsStarted.countDown(); try { if(!dnsRelease.await(5,TimeUnit.SECONDS)) throw new UnknownHostException(); } catch(InterruptedException e) { throw new UnknownHostException(); } return List.of(InetAddress.getByName("127.0.0.1")); };
    OkHttpClient client = new OkHttpClient.Builder().dns(dns).proxy(new Proxy(Proxy.Type.HTTP, new InetSocketAddress("127.0.0.1", server.getAddress().getPort()))).build();
    ScopedMediaQueue q = new ScopedMediaQueue(client, new File(args[0]), 1, 2);
    String base="http://127.0.0.1:"+server.getAddress().getPort()+"/";
    String blockedBase="https://fixture.invalid:"+server.getAddress().getPort()+"/";
    try {
      try { q.activateScope(0,blockedBase,"old"); throw new AssertionError("unissued ticket accepted"); } catch(IllegalStateException expected) { }
      long first=q.beginTransition(true); q.activateScope(first, blockedBase, "old"); Result active=new Result(), queued=new Result();
      q.submit(blockedBase, blockedBase+"ok", "old", 1024, ".png", active);
      if(!dnsStarted.await(5, TimeUnit.SECONDS)) throw new AssertionError("DNS did not start");
      q.submit(blockedBase, blockedBase+"ok", "old", 1024, ".png", queued);
      Result queued2=new Result() { @Override public void failure() { super.failure(); throw new RuntimeException("fixture"); } }, full=new Result();
      q.submit(blockedBase, blockedBase+"ok", "old", 1024, ".png", queued2);
      q.submit(blockedBase, blockedBase+"ok", "old", 1024, ".png", full);
      if(!full.done.await(2, TimeUnit.SECONDS) || !full.failed) throw new AssertionError("queue limit not enforced");
      long logout=q.beginTransition(false);
      try { q.activateScope(logout,blockedBase,"old"); throw new AssertionError("logout ticket accepted"); } catch(IllegalStateException expected) { }
      if(!queued2.done.await(2, TimeUnit.SECONDS) || !queued2.failed) throw new AssertionError("second queued request not cancelled");
      if(!queued.done.await(2, TimeUnit.SECONDS) || !queued.failed) throw new AssertionError("queued request not cancelled");
      dnsRelease.countDown();
      if(!active.done.await(5, TimeUnit.SECONDS) || !active.failed) throw new AssertionError("active request not cancelled");
      if(hits.get()!=0) throw new AssertionError("request after revoke");
      Result stale=new Result(); q.submit(blockedBase,blockedBase+"ok","old",1024,".png",stale);
      if(!stale.done.await(2,TimeUnit.SECONDS) || !stale.failed) throw new AssertionError("stale scope accepted");
      try { q.activateScope(first,blockedBase,"old"); throw new AssertionError("old scope reactivated"); }
      catch(IllegalStateException expected) { }
      long second=q.beginTransition(true); q.activateScope(second,base,"new"); Result fresh=new Result(); q.submit(base,base+"ok","new",1024,".png",fresh);
      if(!fresh.done.await(5,TimeUnit.SECONDS) || fresh.file==null || !Files.readString(fresh.file.toPath()).equals("ok")) throw new AssertionError("new scope failed");
      q.beginTransition(false);
      if(fresh.file.exists()) throw new AssertionError("delivered file retained after logout");
      long resumed=q.beginTransition(true); q.activateScope(resumed,base,"new");
      Result badHash=new Result(); q.submitVerified(base,base+"ok","new",1024,".bin", "0000000000000000000000000000000000000000000000000000000000000000",badHash);
      if(!badHash.done.await(5,TimeUnit.SECONDS) || !badHash.failed) throw new AssertionError("wrong digest accepted");
      Result goodHash=new Result(); q.submitVerified(base,base+"ok","new",1024,".apk", "2689367b205c16ce32ed4200942b8b8b1e262dfc70d9bc9fbc77c49699a4f1df",goodHash);
      if(!goodHash.done.await(5,TimeUnit.SECONDS) || goodHash.file==null) throw new AssertionError("correct digest rejected");
      if(!goodHash.file.delete()) throw new AssertionError("cannot remove verified fixture");
      Result successThrows = new Result() { @Override public void success(File f) { throw new RuntimeException("fixture"); } };
      q.submit(base,base+"ok","new",1024,".png",successThrows);
      if(!successThrows.done.await(5,TimeUnit.SECONDS) || !successThrows.failed) throw new AssertionError("throwing success left promise pending");
      Result tooLarge=new Result(); q.submit(base,base+"ok","new",1,".png",tooLarge);
      if(!tooLarge.done.await(5,TimeUnit.SECONDS) || !tooLarge.failed) throw new AssertionError("size limit not enforced");
      Result redirected=new Result(); q.submit(base,base+"redirect","new",1024,".png",redirected);
      if(!redirected.done.await(5,TimeUnit.SECONDS) || !redirected.failed || hits.get()!=5) throw new AssertionError("redirect followed");
      Result truncated=new Result(); q.submit(base,base+"truncated","new",1024,".png",truncated);
      if(!truncated.done.await(5,TimeUnit.SECONDS) || !truncated.failed || truncated.file!=null) throw new AssertionError("incomplete Content-Length accepted");
      Result streamed=new Result(); q.submit(base,base+"stream","new",1024,".png",streamed);
      if(!streamStarted.await(5,TimeUnit.SECONDS)) throw new AssertionError("stream did not start");
      q.beginTransition(false);
      if(!streamed.done.await(5,TimeUnit.SECONDS) || !streamed.failed) throw new AssertionError("stream not cancelled");
      streamRelease.countDown();
      File[] remaining = new File(args[0]).listFiles();
      if(remaining != null && remaining.length != 0) throw new AssertionError("partial file retained");
      String insecure="http://foreign.invalid:"+server.getAddress().getPort()+"/";
      long unsafeTicket=q.beginTransition(true); q.activateScope(unsafeTicket,insecure,"new");
      Result unsafe=new Result(); q.submit(insecure,insecure+"ok","new",1024,".png",unsafe);
      if(!unsafe.done.await(5,TimeUnit.SECONDS) || !unsafe.failed || hits.get()!=5) throw new AssertionError("non-loopback plaintext accepted");
      File blockedDirectory = new File(args[0], "blocked");
      if(!blockedDirectory.mkdir() || !new File(blockedDirectory,"child").createNewFile()) throw new AssertionError("fixture failure");
      try { q.beginTransition(true); throw new AssertionError("cleanup failure accepted"); } catch (IllegalStateException expected) { }
      Result rejected = new Result(); q.submit(insecure,insecure+"ok","new",1024,".png",rejected);
      if(!rejected.done.await(2,TimeUnit.SECONDS) || !rejected.failed) throw new AssertionError("scope survived cleanup failure");
      if(!new File(blockedDirectory,"child").delete()) throw new AssertionError("fixture cleanup failure");
      long retry=q.beginTransition(true); q.activateScope(retry,base,"new");
      Result afterRetry = new Result(); q.submit(base,base+"ok","new",1024,".png",afterRetry);
      if(!afterRetry.done.await(5,TimeUnit.SECONDS) || afterRetry.file==null) throw new AssertionError("scope did not recover");
      q.close();
      if(afterRetry.file.exists()) throw new AssertionError("delivered file retained after bridge close");
    } finally { dnsRelease.countDown(); streamRelease.countDown(); q.close(); server.stop(0); }
  }
}
''')
    subprocess.run(['javac', '-cp', cp, '-d', str(tmp_path), str(source), str(harness)], check=True, capture_output=True, timeout=30)
    subprocess.run(['java', '-cp', str(tmp_path) + os.pathsep + cp, 'QueueHarness', str(tmp_path / 'files')], check=True, capture_output=True, timeout=15)
