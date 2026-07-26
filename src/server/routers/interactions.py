import json
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from server.security.discord_verify import verify_discord_signature
from server.handlers.drop_handler import drop_handler
from server.handlers.inventory_handler import inventory_handler
from server.handlers.view_handler import view_handler
from server.handlers.status import status_handler
import os
from dotenv import load_dotenv

load_dotenv()
GUILD = os.getenv("GUILD")
if not GUILD:
    GUILD = None

router = APIRouter()

@router.post("/interactions")
async def interactions(request: Request, background_tasks: BackgroundTasks):
    print("Interactions reached")
    body = await request.body()

    verify_discord_signature(request, body)

    try:
        payload = await request.json()
    except json.JSONDecodeError:
        raise HTTPException(400, "Invalid JSON")

    repository = request.app.state.repository

    try:
        interaction_type = payload["type"]
    except (KeyError, TypeError):
        raise HTTPException(400, "Missing field: type")

    interaction_id = payload.get("id")
    interaction_name = None
    

    if interaction_type == 1: # PING
        return {"type" : 1}
    
    try:
        user_id = int(payload["member"]["user"]["id"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Missing/invalid field: member.user.id")
    
    try:
        application_id = payload["application_id"]
        interaction_token = payload["token"]
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Missing/invalid field: payload['application_id] or payload['token']")

    if interaction_type == 2: # Slash commands
        try:
            command = payload["data"]["name"]
            interaction_name = command
        except (KeyError, TypeError, ValueError):
            raise HTTPException(400, "Missing field: payload['data']['name']")

        if command == "drop":
            guild_id = payload.get("guild_id")
            print(f"Guild ID: {guild_id}")

            channel_id = None
            channel_id_raw = payload.get("channel_id")
            try:
                if channel_id_raw is not None:
                    channel_id = int(channel_id_raw)
            except (TypeError, ValueError):
                pass

            # return await drop_handler(user_id, repository)
            if GUILD and guild_id == GUILD:
                background_tasks.add_task(
                    drop_handler,
                    application_id,
                    interaction_token,
                    user_id,
                    channel_id,
                    repository,
                    interaction_id=interaction_id,
                    guild_id=GUILD
                )
            else:
                background_tasks.add_task(
                    drop_handler,
                    application_id,
                    interaction_token,
                    user_id,
                    channel_id,
                    repository,
                    interaction_id=interaction_id
                )
        elif command == "inventory":
            background_tasks.add_task(
                inventory_handler,
                application_id,
                interaction_token,
                user_id,
                repository,
                owner_id=None,
                page=1,
                response_type=4,
                interaction_id=interaction_id
            )
        elif command == "view":
            try:
                public_code = payload["data"]["options"][0]["value"]
                background_tasks.add_task(
                    view_handler,
                    application_id,
                    interaction_token,
                    user_id,
                    repository,
                    public_code,
                    interaction_id=interaction_id
                )
            except (KeyError, TypeError, IndexError):
                raise HTTPException(400, "Missing field: options[0].value")
        elif command == "status":
            return await status_handler(user_id, response_type=4)
        
        # RETURNS A DEFERRED MESSAGE TO BE EDITED BY BACKGROUND WORKER
        return {"type": 5}
        
    elif interaction_type == 3: # Component clicks (like buttons)
        try:
            custom_id = payload["data"]["custom_id"]
            interaction_name = custom_id
        except (KeyError, TypeError):
            raise HTTPException(400, "Missing field: data.custom_id")

        parts = custom_id.split(":")
        scope = parts[0]

        if scope == "inventory":
            try:
                scope, owner_id, action, page = parts
                page = int(page)
            except (ValueError, TypeError):
                raise HTTPException(400, "Invalid inventory custom_id format")

            if action == "prev":
                background_tasks.add_task(
                    inventory_handler,
                    application_id,
                    interaction_token,
                    user_id,
                    repository,
                    owner_id=int(owner_id),
                    page=page - 1,
                    response_type=7,
                    interaction_id=interaction_id
                )
                # return await inventory_handler(user_id, repository, owner_id=int(owner_id), page=page - 1, response_type=7)
            elif action == "next":
                background_tasks.add_task(
                    inventory_handler,
                    application_id,
                    interaction_token,
                    user_id,
                    repository,
                    owner_id=int(owner_id),
                    page=page + 1,
                    response_type=7,
                    interaction_id=interaction_id
                )
                # return await inventory_handler(user_id, repository, owner_id=int(owner_id), page=page + 1, response_type=7)
            else:
                raise HTTPException(400, "Invalid inventory action")

            return {"type": 6}
        if scope == "status":
            return await status_handler(user_id, response_type=7)
        
    elif interaction_type == 5: # modal/forms
        pass

    print(f"Interaction received: id={interaction_id} type={interaction_type} name={interaction_name}")


    return {"type": 4, "data": {"content": "Unhandled."}}
