package dk.srvlab.jarvis.mobile;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.URI;
import java.net.Proxy;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import okhttp3.Call;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.ResponseBody;

/** An in-process scope fence. The caller must set and clear scope from auth transitions. */
public final class ScopedMediaQueue implements AutoCloseable {
  public interface Completion { void success(File file); void failure(); }
  private final Object lock = new Object();
  private final ThreadPoolExecutor workers;
  private final OkHttpClient client;
  private final File directory;
  private final Set<Job> jobs = new HashSet<>();
  private String base, token;
  private long generation;
  private long scopeEpoch = 0;
  private boolean closed, transitionAllowsActivation;

  public ScopedMediaQueue(OkHttpClient client, File directory, int parallelism, int capacity) {
    this.client = client.newBuilder().proxy(Proxy.NO_PROXY).followRedirects(false).followSslRedirects(false)
        .callTimeout(40, TimeUnit.SECONDS).build();
    this.directory = directory;
    this.workers = new ThreadPoolExecutor(parallelism, parallelism, 0, TimeUnit.SECONDS,
        new ArrayBlockingQueue<>(capacity));
  }

  /** Starts an auth transition and revokes all previously issued tickets. */
  public long beginTransition(boolean allowActivation) {
    synchronized (lock) {
      if (closed || scopeEpoch == Long.MAX_VALUE) throw new IllegalStateException("closed");
      cancelLocked();
      long ticket = ++scopeEpoch;
      transitionAllowsActivation = false;
      clearFilesLocked();
      transitionAllowsActivation = allowActivation;
      return ticket;
    }
  }

  private void clearFilesLocked() {
    if (!directory.exists()) return;
    File[] files = directory.listFiles();
    if (files == null) throw new IllegalStateException("protected cache unavailable");
    for (File file : files) {
      if (!file.delete() && file.exists()) throw new IllegalStateException("protected cache unavailable");
    }
  }

  /** A ticket is one-shot and is valid only until the next transition. */
  public void activateScope(long ticket, String base, String token) {
    if (base == null || token == null || token.isEmpty()) throw new IllegalArgumentException("invalid scope");
    synchronized (lock) {
      if (closed || !transitionAllowsActivation || ticket == 0 || ticket != scopeEpoch || this.base != null) throw new IllegalStateException("stale scope");
      this.base = base;
      this.token = token;
      transitionAllowsActivation = false;
    }
  }

  private void cancelLocked() {
    generation++;
    base = null;
    token = null;
    for (Job job : new ArrayList<>(jobs)) {
      job.call.cancel();
      if (workers.remove(job)) job.failLocked();
    }
  }

  public void submit(String base, String address, String token, long limit, String suffix, Completion completion) {
    submitInternal(base, address, token, limit, suffix, null, completion);
  }

  public void submitVerified(String base, String address, String token, long limit, String suffix, String sha256, Completion completion) {
    if (sha256 == null || !sha256.matches("[0-9a-f]{64}")) { notifyFailure(completion); return; }
    submitInternal(base, address, token, limit, suffix, sha256, completion);
  }

  private void submitInternal(String base, String address, String token, long limit, String suffix, String sha256, Completion completion) {
    synchronized (lock) {
      try {
        if (closed || this.base == null || !this.base.equals(base) || !this.token.equals(token)
            || token.indexOf('\r') >= 0 || token.indexOf('\n') >= 0 || limit <= 0 || limit > 200L * 1024 * 1024
            || suffix == null || !(suffix.matches("\\.(bin|png|jpg|jpeg|gif|webp|avif|mp4|webm|pdf)")
                || (expectedApk(sha256, suffix)))) throw new IllegalArgumentException();
        URI configured = new URI(base), target = new URI(address);
        String scheme = configured.getScheme() == null ? "" : configured.getScheme().toLowerCase(Locale.ROOT);
        if ((!scheme.equals("http") && !scheme.equals("https")) || configured.getHost() == null || target.getHost() == null
            || (scheme.equals("http") && !isLiteralLoopback(configured.getHost()))
            || configured.getUserInfo() != null || target.getUserInfo() != null || !scheme.equalsIgnoreCase(target.getScheme())
            || !configured.getHost().equalsIgnoreCase(target.getHost()) || port(configured) != port(target)) throw new IllegalArgumentException();
        Request request = new Request.Builder().url(address).header("Authorization", "Bearer " + token).build();
        Job job = new Job(client.newCall(request), generation, limit, suffix, sha256, completion);
        jobs.add(job);
        try { workers.execute(job); } catch (RuntimeException e) { job.failLocked(); }
      } catch (Exception e) { notifyFailure(completion); }
    }
  }

  private final class Job implements Runnable {
    final Call call;
    final long scopeGeneration, limit;
    final String suffix, expectedSha256;
    final Completion completion;
    boolean completed;
    Job(Call call, long scopeGeneration, long limit, String suffix, String expectedSha256, Completion completion) {
      this.call = call; this.scopeGeneration = scopeGeneration; this.limit = limit; this.suffix = suffix; this.expectedSha256 = expectedSha256; this.completion = completion;
    }
    void failLocked() {
      if (!completed) { completed = true; jobs.remove(this); notifyFailure(completion); }
    }
    @Override public void run() {
      File file = null;
      try (Response response = call.execute()) {
        if (!response.isSuccessful()) throw new IllegalStateException();
        ResponseBody body = response.body();
        if (body == null || body.contentLength() > limit) throw new IllegalStateException();
        FileOutputStream stream;
        // Creation and revocation must be ordered even while the response arrives.
        synchronized (lock) {
          if (scopeGeneration != generation || call.isCanceled() || closed) throw new IllegalStateException();
          if (!directory.exists() && !directory.mkdirs() && !directory.isDirectory()) throw new IllegalStateException();
          file = File.createTempFile("protected-", suffix, directory);
          stream = new FileOutputStream(file);
        }
        MessageDigest digest = expectedSha256 == null ? null : MessageDigest.getInstance("SHA-256");
        try (FileOutputStream output = stream; InputStream input = body.byteStream()) {
          byte[] bytes = new byte[16384]; long total = 0; int n;
          while ((n = input.read(bytes)) != -1) {
            total += n;
            if (total > limit) throw new IllegalStateException();
            if (digest != null) digest.update(bytes, 0, n);
            output.write(bytes, 0, n);
          }
        }
        if (digest != null) {
          StringBuilder actual = new StringBuilder();
          for (byte b : digest.digest()) actual.append(String.format(Locale.ROOT, "%02x", b & 0xff));
          if (!expectedSha256.equals(actual.toString())) throw new IllegalStateException();
        }
        synchronized (lock) {
          if (scopeGeneration != generation || call.isCanceled() || closed) throw new IllegalStateException();
          completion.success(file); completed = true; jobs.remove(this); file = null;
        }
      } catch (Exception e) {
        if (file != null) { file.delete(); file = null; }
        synchronized (lock) { failLocked(); }
      } finally {
        if (file != null) file.delete();
      }
    }
  }

  private static boolean isLiteralLoopback(String host) {
    return "127.0.0.1".equals(host) || "::1".equals(host) || "[::1]".equals(host);
  }

  private static boolean expectedApk(String sha256, String suffix) { return sha256 != null && ".apk".equals(suffix); }

  private static void notifyFailure(Completion completion) {
    try { completion.failure(); } catch (RuntimeException ignored) { /* lifecycle cancellation must continue */ }
  }

  private static int port(URI uri) {
    return uri.getPort() >= 0 ? uri.getPort() : ("https".equalsIgnoreCase(uri.getScheme()) ? 443 : 80);
  }

  @Override public void close() {
    synchronized (lock) { closed = true; cancelLocked(); workers.shutdown(); clearFilesLocked(); }
  }
}
