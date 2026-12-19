package dk.srvlab.jarvis.mobile;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URI;
import java.net.URL;
import java.util.Locale;

/** A bounded credentialed download that never follows redirects. */
public final class SafeMediaDownload {
  private SafeMediaDownload() {}

  public static File download(String base, String address, String token, long limit, File directory) throws Exception {
    return download(base, address, token, limit, directory, ".bin");
  }

  public static File download(String base, String address, String token, long limit, File directory, String suffix) throws Exception {
    if (suffix == null || !suffix.matches("\\.(bin|png|jpg|jpeg|gif|webp|avif|mp4|webm|pdf)")) {
      throw new IllegalArgumentException("invalid protected download");
    }
    URI configured = new URI(base);
    URI target = new URI(address);
    String scheme = configured.getScheme() == null ? "" : configured.getScheme().toLowerCase(Locale.ROOT);
    if ((!scheme.equals("http") && !scheme.equals("https")) || configured.getHost() == null || target.getHost() == null
        || configured.getUserInfo() != null || target.getUserInfo() != null
        || !scheme.equalsIgnoreCase(target.getScheme()) || !configured.getHost().equalsIgnoreCase(target.getHost())
        || port(configured) != port(target) || token == null || token.isEmpty()
        || token.indexOf('\r') >= 0 || token.indexOf('\n') >= 0 || limit <= 0 || limit > 200L * 1024 * 1024) {
      throw new IllegalArgumentException("invalid protected download");
    }
    if (!directory.exists() && !directory.mkdirs()) throw new IllegalStateException("storage unavailable");
    File file = File.createTempFile("protected-", suffix, directory);
    HttpURLConnection conn = null;
    try {
      conn = (HttpURLConnection) new URL(address).openConnection(Proxy.NO_PROXY);
      conn.setInstanceFollowRedirects(false);
      conn.setConnectTimeout(10000);
      conn.setReadTimeout(10000);
      conn.setRequestProperty("Authorization", "Bearer " + token);
      int status = conn.getResponseCode();
      if (status < 200 || status >= 300) throw new IllegalStateException("download rejected");
      long length = conn.getContentLengthLong();
      if (length > limit) throw new IllegalStateException("download too large");
      try (InputStream input = conn.getInputStream(); FileOutputStream output = new FileOutputStream(file)) {
        byte[] buffer = new byte[16384];
        long total = 0;
        int n;
        while ((n = input.read(buffer)) != -1) {
          total += n;
          if (total > limit) throw new IllegalStateException("download too large");
          output.write(buffer, 0, n);
        }
      }
      return file;
    } catch (Exception e) {
      file.delete();
      throw e;
    } finally {
      if (conn != null) conn.disconnect();
    }
  }

  private static int port(URI uri) {
    if (uri.getPort() >= 0) return uri.getPort();
    return "https".equalsIgnoreCase(uri.getScheme()) ? 443 : 80;
  }
}
