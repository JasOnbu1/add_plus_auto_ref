import random
import string
import time
import csv
import datetime
from urllib.parse import parse_qs, unquote, urlparse
from curl_cffi.requests import AsyncSession
from loguru import logger
import asyncio
import sys
import os
import threading
from asyncio import Semaphore
from urllib.parse import urlparse, parse_qs


INVITE_CODE = "minh_jas"
logger.remove()
logger.add(
    sys.stdout,
    colorize=True,
    format="<g>{time:HH:mm:ss:SSS}</g> | <c>{level}</c> | <level>{message}</level>",
)
logger.add(
    "errors.log",
    format="{time:YYYY-MM-DD at HH:mm:ss} | {level} | {message}",
    level="ERROR",
    rotation="1 MB"
)

file_lock = threading.Lock()
asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

token_file = "auth_code.txt"
user_data_file = "connectX.csv"
private_keys_file = "privatekeys.txt" # checkin daily purpose

def remove_line_immediately(line_to_remove, file_path):
    with file_lock:
        with open(file_path, "r", encoding="utf-8") as file, open("temp.txt", "w", encoding="utf-8") as temp:
            for line in file:
                if line.strip() != line_to_remove:
                    temp.write(line)
        os.remove(file_path)
        os.rename("temp.txt", file_path)     
        with open(file_path, "r", encoding="utf-8") as file:
            lines = file.read().splitlines()
            logger.info(f"remaining rows: {len(lines)}")   

def load_lines(file_path):
    with open(file_path, "r") as file:
        lines = file.readlines()
    lines = [line.strip() for line in lines]
    return lines


class Twitter:
    def __init__(self, auth_token,proxy):
        self.auth_token = auth_token
        bearer_token = "Bearer AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA"
        defaulf_headers = {
            "origin": "https://twitter.com",
            "x-twitter-active-user": "yes",
            "x-twitter-client-language": "en",
            "authorization": bearer_token,
        }
        defaulf_cookies = {"auth_token": auth_token}
        self.Twitter = AsyncSession(
            headers=defaulf_headers,
            cookies=defaulf_cookies,
            timeout=120,
            impersonate="chrome120",
            proxy=f"http://{proxy}",
        )
        self.auth_code = None
        self.oauth_token = None


    async def get_auth_code(self, client_id, state, code_challenge):
        try:
            params = {
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": "https%3A%2F%2Faddplus.org%2Fapi%2Fauth%2Fcallback%2Ftwitter",
                "scope": "users.read+tweet.read+offline.access",
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }

            response = await self.Twitter.get(
                "https://x.com/i/api/2/oauth2/authorize", params=params
            )
            if "code" in response.json() and response.json()["code"] == 353:
                self.Twitter.headers.update({"x-csrf-token": response.cookies["ct0"]})
                return await self.get_auth_code(client_id, state, code_challenge)
            elif response.status_code == 429:
                await asyncio.sleep(5)
                return await self.get_auth_code(client_id, state, code_challenge)
            elif "auth_code" in response.json():
            
                self.auth_code = response.json()["auth_code"]
                logger.success(f"Obtained auth_code: {self.auth_code}")
                return True
            logger.info(f"{self.auth_token} Auth code: {response.json()}")
            logger.error(f"{self.auth_token} Failed to obtain auth code")
            if not os.path.exists("token_die.csv"):
                with open("token_die.csv", "w", newline="") as f:  # Create the file
                    pass  
            with open("token_die.csv", "a", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(
                    [self.auth_token]
                )
            remove_line_immediately(self.auth_token,token_file)
            return False
        except Exception as e:
            logger.error(e)
            return False
        
    async def twitter_authorize(self, client_id, state, code_challenge):
        try:
            if not await self.get_auth_code(client_id, state, code_challenge):
                return False
            data = {
                "approval": "true",
                "code": self.auth_code,
            }
            response = await self.Twitter.post(
                "https://twitter.com/i/api/2/oauth2/authorize", data=data
            )
            if "redirect_uri" in response.text:
                logger.success(f"Got redirect url: {response.json()['redirect_uri']}")
                return response.json()["redirect_uri"]
            elif response.status_code == 429:
                await asyncio.sleep(5)
                return self.twitter_authorize(client_id, state, code_challenge)
            logger.error(f"{self.auth_token}  Twitter authorization failed")
        except Exception as e:
            logger.error(f"{self.auth_token}  Twitter authorization exception: {e}")
    def get_auth_code_value(self):
        return self.auth_code
    

class MainClass:
    def __init__(self,private_key:str="", 
                 auth_token: str = "",
                 ref_code: str = INVITE_CODE,) -> None:
        user_agents = load_lines("ua.txt")
        ua = random.choice(user_agents)
        self.headers = {
            "Accept": "*/*",
            "Accept-Language": "en-US,en;q=0.9",
            "Connection": "keep-alive",
            "Content-Type": "application/json",
            "Referer": f"https://addplus.org/boost/{INVITE_CODE}",
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
            "user-agent": ua
        }
        proxies = load_lines("proxy.txt")
        proxy = random.choice(proxies)
        self.ref_code = ref_code
        self.http = AsyncSession(
            timeout=120,
            headers=self.headers,
            impersonate="chrome120",
            proxy =f"http://{proxy}"
        )

        self.cookies={}
        self.twitter = Twitter(auth_token=auth_token,proxy=proxy)
        self.auth_token = auth_token
        self.GeneratedState = None
        self.email = None
        self.invitationCode = None
        self.private_key = private_key
        self.crsf_token = None    

    async def get_cookie(self):
        res = await self.http.get(
            "https://addplus.org/api/auth/session",
            headers=self.headers,
            verify=False
        )

        if res.status_code == 200:
            # Extract 'Set-Cookie' headers manually
            set_cookie_headers = res.headers.get_list("Set-Cookie") if hasattr(res.headers, "get_list") else [res.headers.get("Set-Cookie", "")]
            for set_cookie in set_cookie_headers:
                parts = set_cookie.split(";")[0]  # Only keep cookie name=value
                if "=" in parts:
                    name, value = parts.split("=", 1)
                    self.cookies[name.strip()] = value.strip()

            logger.success(f"Cookies obtained: {self.cookies}")
            return True
        else:
            logger.error(f"Failed to get cookies, status code: {res.status_code}")
            return False


    async def connect_twitter(self):
        if not await self.get_cookie():
            return False
        res = await self.http.get("https://addplus.org/api/auth/csrf", headers=self.headers, cookies=self.cookies, verify=False)
        if res.status_code == 200:
            csrf_token = res.json().get("csrfToken")
            logger.success(f"CSRF token obtained: {csrf_token}")
            if not csrf_token:
                logger.error("CSRF token not found in response")
                return False
       
        payload = {
                "csrfToken": csrf_token,
                "callbackUrl": "https://addplus.org/boost/minh_jas"
            }
        temp_headers = {
                    "accept": "*/*",
                    "accept-encoding": "gzip",
                    "accept-language": "vi-VN,vi;q=0.9",
                    "connection": "keep-alive",
                    "content-type": "application/x-www-form-urlencoded",
                    "host": "addplus.org",
                    "origin": "https://addplus.org",
                    "referer": "https://addplus.org/boost/minh_jas",
                    "sec-ch-ua": '"Not)A;Brand";v="8", "Chromium";v="138", "Google Chrome";v="138"',
                    "sec-ch-ua-mobile": "?0",
                    "sec-ch-ua-platform": '"Windows"',
                    "sec-fetch-dest": "empty",
                    "sec-fetch-mode": "cors",
                    "sec-fetch-site": "same-origin",
                    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36",
                    "x-auth-return-redirect": "1",
                }
        res = await self.http.post(
            "https://addplus.org/api/auth/signin/twitter", headers=temp_headers, cookies=self.cookies, data=payload)
       
        if res.status_code != 200:
            logger.error("Twitter sign-in request failed")
            return False

        json_data = res.json()
        auth_url = json_data.get("url")
        if not auth_url:
            logger.error("No redirect URL found in response")
            return False

        # === Step 4: Extract OAuth Params from URL ===
        parsed = urlparse(auth_url)
        query = parse_qs(parsed.query)
        client_id = query.get("client_id", [None])[0]
        state = query.get("state", [None])[0]
        code_challenge = query.get("code_challenge", [None])[0]
        logger.success(f"Extracted client_id: {client_id}, state: {state}, code_challenge: {code_challenge}")
        
        url = await self.twitter.twitter_authorize(
                        client_id, state, code_challenge
                    )
        if url:
                logger.success(f"Found Twitter URL: {url}")
                res = await self.http.get(url, headers=self.headers, cookies=self.cookies, verify=False)
                if res.status_code == 200:
                    logger.success("Successfull get the twitter url")
                    self.oauth_token = self.twitter.get_auth_code_value()
                    if not self.oauth_token:
                        logger.error("Failed to get OAuth token")
                        return False
                    logger.success(f"OAuth token: {self.oauth_token}")
                    return url
    
    async def get_full_cookies(self):
        url = await self.connect_twitter()
        if not url:
            return False
        res = await self.http.get("url", headers=self.headers, cookies=self.cookies, verify=False)
        if res.status_code == 200:
            # Extract 'Set-Cookie' headers manually
            set_cookie_headers = res.headers.get_list("Set-Cookie") if hasattr(res.headers, "get_list") else [res.headers.get("Set-Cookie", "")]
            for set_cookie in set_cookie_headers:
                parts = set_cookie.split(";")[0]
                if "=" in parts:
                    name, value = parts.split("=", 1)
                    self.cookies[name.strip()] = value.strip()
            logger.success(f"Full cookies obtained: {self.cookies}")
            return True
        
        




        


            



async def worker(auth_token, sem: Semaphore):
    async with sem:
        client = MainClass(auth_token)
        await client.get_full_cookies()

# === Main Runner ===
async def main():
    tokens = load_lines("auth_code.txt")
    sem = Semaphore(1)  # limit to 5 concurrent workers

    tasks = [worker(token, sem) for token in tokens]
    await asyncio.gather(*tasks)

if __name__ == "__main__":
    asyncio.run(main())