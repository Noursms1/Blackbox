import java.sql.Connection;
public class SqliSafe {
    public void run(Connection conn, String userId) throws Exception {
        var ps = conn.prepareStatement("SELECT * FROM users WHERE id=?");
        ps.setString(1, userId);
        ps.executeQuery();
    }
}
