import java.sql.Statement;
public class Sqli {
    public void run(Statement stmt, String userId) throws Exception {
        stmt.executeQuery("SELECT * FROM users WHERE id=" + userId);
    }
}
