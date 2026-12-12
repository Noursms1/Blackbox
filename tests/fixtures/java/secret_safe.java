public class SecretsSafe {
    String apiKey = System.getenv("API_KEY");
    String password = "${DB_PASSWORD}";
}
