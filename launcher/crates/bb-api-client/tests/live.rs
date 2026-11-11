//! Live tests against the running bb-api (gated: `BB_API_LIVE=1`, otherwise a SKIP line is printed).
//! Run through `launcher/tests/p165-live.ps1`, which makes a disposable core account (`BBLTEST<6 digits>`,
//! gmlevel 1 so it gets the `test` feed channel), runs this, and always deletes every row it caused.
//!
//! Env: `BB_API_LIVE_ACCOUNT`, `BB_API_LIVE_PASSWORD` (required); `BB_API_LIVE_URL` (default
//! http://127.0.0.1:8095/); `BB_API_LIVE_REGISTER_NAME` (a BBLTEST name for one register call);
//! `BB_API_LIVE_ORIGIN` (default http://127.0.0.1:4321, a `web.origins` entry); `BB_API_LIVE_FEED` (Caddy feed URL
//! for the forward_auth checks, e.g. http://127.0.0.1:8380/).
//!
//! Login rate limit is 5/min per IP and per account: this test makes exactly 2 login calls (1 wrong password).
//! Output lines `PASS …` / `INFO …` never contain passwords or tokens.

use base64::Engine as _;
use bb_api_client::{ApiClient, ContentKind, Password};
use sha2::{Digest, Sha256};

fn env(k: &str) -> String {
    std::env::var(k).unwrap_or_default()
}

fn pass(step: &str) {
    println!("PASS {step}");
}

async fn feed_get(feed: &str, path: &str, token: Option<&str>) -> u16 {
    let c = reqwest::Client::builder()
        .no_proxy()
        .timeout(std::time::Duration::from_secs(10))
        .build()
        .unwrap();
    let mut rq = c.get(format!("{}{}", feed.trim_end_matches('/'), path));
    if let Some(t) = token {
        rq = rq.header("Authorization", format!("Bearer {t}"));
    }
    rq.send().await.map(|r| r.status().as_u16()).unwrap_or(0)
}

fn solve_altcha(c: &serde_json::Value) -> String {
    let salt = c["salt"].as_str().unwrap();
    let challenge = c["challenge"].as_str().unwrap();
    let max = c["maxnumber"].as_u64().unwrap();
    let n = (0..=max)
        .find(|n| hex::encode(Sha256::digest(format!("{salt}{n}").as_bytes())) == challenge)
        .expect("captcha solvable within maxnumber");
    let payload = serde_json::json!({
        "algorithm": c["algorithm"], "challenge": challenge, "number": n, "salt": salt, "signature": c["signature"],
    });
    base64::engine::general_purpose::STANDARD.encode(payload.to_string())
}

#[tokio::test]
async fn live_api_flow() {
    if env("BB_API_LIVE") != "1" {
        println!("SKIP live API tests (BB_API_LIVE != 1)");
        return;
    }
    let account = env("BB_API_LIVE_ACCOUNT");
    let pw = env("BB_API_LIVE_PASSWORD");
    assert!(
        account.starts_with("BBLTEST"),
        "only disposable BBLTEST accounts"
    );
    assert!(!pw.is_empty(), "BB_API_LIVE_PASSWORD missing");
    let base = std::env::var("BB_API_LIVE_URL").unwrap_or_else(|_| "http://127.0.0.1:8095/".into());
    let feed = env("BB_API_LIVE_FEED");
    let anon = ApiClient::new(&base).expect("base url ok");
    let device = "bbltest-device-0000000000000000";
    let mut steps = 0;
    macro_rules! ok {
        ($s:expr) => {{
            steps += 1;
            pass($s);
        }};
    }

    let h = anon.health().await.expect("health");
    assert!(h.ok);
    ok!(&format!("health ok=true version={}", h.version));

    // failed login #1 (of max 2 failures)
    let e = anon
        .login(
            &account,
            Password::new("Wrong-Password-1".into()),
            device,
            "BBLTEST PC",
        )
        .await
        .unwrap_err();
    assert_eq!(
        (e.status, e.code.as_str()),
        (Some(401), "invalid_credentials")
    );
    assert!(e.is_unauthorized());
    ok!("wrong password -> 401 invalid_credentials");

    let l = anon
        .login(
            &account.to_lowercase(),
            Password::new(pw.clone()),
            device,
            "BBLTEST PC",
        )
        .await
        .expect("login");
    assert_eq!(
        l.account.name, account,
        "account name upper-cased like the authserver"
    );
    assert!(l.session.token.len() > 32 && l.feed_token.token.starts_with("bbf_"));
    ok!(&format!(
        "login -> account {} (id {}), session until {}, feed token channels {:?} until {}",
        l.account.name,
        l.account.id,
        l.session.expires_at,
        l.feed_token.channels,
        l.feed_token.expires_at
    ));
    let me = anon.clone().with_bearer(l.session.token.clone());

    let s = me.session().await.expect("session");
    assert_eq!(s.account, l.account);
    ok!(&format!(
        "session -> {} until {}",
        s.account.name, s.expires_at
    ));

    let chars = me.characters().await.expect("characters");
    assert!(chars.is_empty());
    ok!("account characters -> [] (new account)");
    let del = me.characters_deleted().await.expect("deleted");
    assert!(del.is_empty());
    ok!("deleted characters -> []");
    let st = me.stats().await.expect("stats");
    assert_eq!(st["characters"], 0);
    assert!(st["byClass"].is_array() && st["table"].is_array());
    ok!(&format!(
        "stats -> characters 0, maxLevel {}, achievements {}",
        st["maxLevel"], st["achievements"]
    ));
    let fr = me.friends().await.expect("friends");
    assert_eq!(fr, serde_json::json!([]));
    ok!("friends/presence -> [] (no characters, so no friend lists)");

    let e = me
        .character_service(4_000_000_000, "rename")
        .await
        .unwrap_err();
    assert_eq!((e.status, e.code.as_str()), (Some(404), "not_found"));
    let e = me.character_service(1, "teleport").await.unwrap_err();
    assert_eq!((e.status, e.code.as_str()), (Some(400), "invalid_input"));
    let e = me.character_restore(4_000_000_000).await.unwrap_err();
    assert_eq!((e.status, e.code.as_str()), (Some(404), "not_found"));
    ok!(
        "character services/restore on a guid the account does not own -> 404, unknown service -> 400"
    );
    match me.character_delete(4_000_000_000, "Nobody").await {
        Err(e) if e.status == Some(404) || e.code == "forbidden" => {
            ok!(&format!(
                "character delete on a foreign guid -> {} {}",
                e.status.unwrap_or(0),
                e.code
            ))
        }
        other => panic!("unexpected delete answer {other:?}"),
    }

    let r = anon.realm_status().await.expect("realm status");
    assert_eq!(r.name, "Bronzebeard - Warcraft Reborn");
    ok!(&format!(
        "realm status -> name \"{}\", online {}, authOnline {}, players {}, uptime {} s, build {}",
        r.name, r.online, r.auth_online, r.players_online, r.uptime_sec, r.build
    ));
    let hist = anon.realm_history("24h").await.expect("history");
    assert_eq!(hist["points"].as_array().map(Vec::len), Some(144));
    ok!("realm status history 24h -> 144 buckets");

    let a = anon
        .armory_search("Bronze", "character")
        .await
        .expect("armory search");
    assert!(a.is_array());
    let g = anon
        .armory_search("Bronze", "guild")
        .await
        .expect("armory guild search");
    assert!(g.is_array());
    let e = anon.armory_search("ab", "character").await.unwrap_err();
    assert_eq!((e.status, e.field.as_deref()), (Some(400), Some("q")));
    let e = anon
        .armory_character("Nosuchcharacterzz")
        .await
        .unwrap_err();
    assert_eq!(e.code, "not_found");
    let e = anon.armory_guild("Nosuchguildzz").await.unwrap_err();
    assert_eq!(e.code, "not_found");
    ok!(&format!(
        "armory search -> {} characters / {} guilds; q<3 -> 400 field q; unknown character/guild -> 404",
        a.as_array().unwrap().len(),
        g.as_array().unwrap().len()
    ));

    let d = anon.db_search("item", "sword", 1).await.expect("db search");
    let first = &d["results"][0];
    assert!(first["id"].as_u64().is_some(), "world DB has swords");
    let id = first["id"].as_u64().unwrap() as u32;
    let item = anon.db_detail("item", id).await.expect("db detail");
    assert_eq!(item["name"], first["name"]);
    let q = anon
        .db_search("quest", "wolf", 1)
        .await
        .expect("quest search");
    let n = anon.db_search("npc", "wolf", 1).await.expect("npc search");
    ok!(&format!(
        "world DB: item search \"sword\" -> {} results (hasMore {}), item {} = {}; quest/npc \"wolf\" -> {}/{}",
        d["results"].as_array().unwrap().len(),
        d["hasMore"],
        id,
        item["name"],
        q["results"].as_array().unwrap().len(),
        n["results"].as_array().unwrap().len()
    ));

    let news = anon.content(ContentKind::News).await.expect("news");
    assert!(news["items"].is_array());
    let pn = anon
        .content(ContentKind::PatchNotes)
        .await
        .expect("patch notes");
    let dev = anon.content(ContentKind::DevFeed).await.expect("dev feed");
    let tl = anon.content(ContentKind::Timeline).await;
    ok!(&format!(
        "content: news {} items, patch-notes {}, dev-feed {}, timeline {}",
        news["items"].as_array().unwrap().len(),
        pn["items"].as_array().map(Vec::len).unwrap_or(0),
        dev["items"].as_array().map(Vec::len).unwrap_or(0),
        match &tl {
            Ok(v) => format!("{} items", v["items"].as_array().map(Vec::len).unwrap_or(0)),
            Err(e) => format!("{} {}", e.status.unwrap_or(0), e.code),
        }
    ));

    let ch = me.feed_channels().await.expect("channels");
    assert!(
        ch.channels
            .iter()
            .any(|c| c.id == "stable" && c.name == "Live" && c.allowed)
    );
    ok!(&format!(
        "feed channels -> {}",
        ch.channels
            .iter()
            .map(|c| format!(
                "{}={}{}",
                c.name,
                c.id,
                if c.allowed { " (allowed)" } else { "" }
            ))
            .collect::<Vec<_>>()
            .join(", ")
    ));
    let test_allowed = ch.channels.iter().any(|c| c.id == "test" && c.allowed);

    if !feed.is_empty() {
        assert_eq!(feed_get(&feed, "/channels/test.json", None).await, 401);
        assert_eq!(
            feed_get(
                &feed,
                "/channels/test.json",
                Some("bbf_not-a-real-token-000000000000")
            )
            .await,
            401
        );
        let want = if test_allowed { 200 } else { 403 };
        assert_eq!(
            feed_get(&feed, "/channels/test.json", Some(&l.feed_token.token)).await,
            want
        );
        assert_ne!(
            feed_get(&feed, "/launcher/", None).await,
            401,
            "public prefix needs no token"
        );
        ok!(&format!(
            "Caddy forward_auth: channels/test.json no token -> 401, bogus token -> 401, session feed token -> {want}"
        ));
    }

    let f2 = me.feed_token().await.expect("feed token rotation");
    assert_ne!(f2.token, l.feed_token.token);
    assert!(f2.expires_at >= l.feed_token.expires_at);
    ok!(&format!(
        "feed token rotation -> new token, channels {:?}, until {}",
        f2.channels, f2.expires_at
    ));
    if !feed.is_empty() {
        assert_eq!(
            feed_get(&feed, "/channels/test.json", Some(&l.feed_token.token)).await,
            401
        );
        let want = if test_allowed { 200 } else { 403 };
        assert_eq!(
            feed_get(&feed, "/channels/test.json", Some(&f2.token)).await,
            want
        );
        ok!(&format!(
            "Caddy forward_auth after rotation: old feed token -> 401 (revoked), new -> {want}"
        ));
    }

    let rf = me.refresh().await.expect("refresh");
    assert_ne!(rf.session.token, l.session.token);
    assert_eq!(rf.account, l.account);
    let e = me.session().await.unwrap_err();
    assert_eq!(e.status, Some(401));
    let me2 = anon.clone().with_bearer(rf.session.token.clone());
    me2.session().await.expect("rotated session works");
    ok!("refresh -> new session token; old token -> 401; new token valid");
    if !feed.is_empty() {
        let want = if test_allowed { 200 } else { 403 };
        assert_eq!(
            feed_get(&feed, "/channels/test.json", Some(&f2.token)).await,
            want
        );
        ok!("feed token survives session rotation (moved to the new session)");
    }

    me2.logout().await.expect("logout");
    let e = me2.session().await.unwrap_err();
    assert_eq!((e.status, e.code.as_str()), (Some(401), "unauthorized"));
    let e = me2.characters().await.unwrap_err();
    assert!(e.is_unauthorized());
    ok!("logout -> 204; old session -> 401 on session and characters");
    if !feed.is_empty() {
        assert_eq!(
            feed_get(&feed, "/channels/test.json", Some(&f2.token)).await,
            401
        );
        ok!("Caddy forward_auth after logout: feed token -> 401 (revoked)");
    }

    let reg = env("BB_API_LIVE_REGISTER_NAME");
    if !reg.is_empty() {
        assert!(reg.starts_with("BBLTEST"));
        let origin =
            std::env::var("BB_API_LIVE_ORIGIN").unwrap_or_else(|_| "http://127.0.0.1:4321".into());
        let ch = anon.captcha_challenge().await.expect("captcha");
        let solved = solve_altcha(&ch);
        let email = format!("{}@example.org", reg.to_lowercase());
        let pw2 = format!("Rg{}x!", &account[7..]);
        let r = anon
            .register(
                &reg,
                &email,
                Password::new(pw2),
                "1",
                &solved,
                Some(&origin),
            )
            .await
            .expect("register");
        assert_eq!(r["status"], "pending");
        ok!(&format!(
            "register {reg} (ALTCHA solved, maxnumber {}, Origin {origin}) -> 202 status pending (email verification; outbox mail not checkable over HTTP)",
            ch["maxnumber"]
        ));
    }

    println!("LIVE RESULT: {steps} steps passed");
}
