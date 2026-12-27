"""Three rival banners. Only the moving player's prompt/task receives their hand."""
import secrets

HP = 3
ROUNDS = 10
BANNERS = ("星骑","潮卫","岚军")
STRIKE, GUARD, HEAL = "突进","架盾","休整"
DECK = (STRIKE,STRIKE,STRIKE,GUARD,HEAL)
RULES = (f"三方各自为战，初始 {HP} 点体力。每次行动摸一张，打出一张。突进使对手失去一点体力，"
         "架盾挡下一击且不叠加，休整回复一点体力且不超过初始值。零体力出局。"
         f"最后一方获胜，{ROUNDS} 轮后依次比较体力和伤害，仍相同则并列。")


def start(r):
    banners=list(BANNERS)
    secrets.SystemRandom().shuffle(banners)
    r.update(banners=banners,hp=[HP]*3,blocked=[False]*3,damage=[0]*3,
             hands=[[STRIKE,secrets.choice(DECK)] for _ in banners])
    secrets.SystemRandom().shuffle(r["queue"])
    r["first_order"]=r["queue"][:]
    draw(r)


def draw(r):
    r["hands"][r["queue"][0]].append(secrets.choice(DECK))


def options(r):
    i=r["queue"][0]
    hand=r["hands"][i]
    result=[]
    if STRIKE in hand:
        result.extend((STRIKE,n,f"突进 → {n+1} 号") for n in r["alive"] if i!=n)
    if HEAL in hand and r["hp"][i]<HP:
        result.append((HEAL,i,"休整 · 回复一点"))
    if GUARD in hand and not r["blocked"][i]:
        result.append((GUARD,i,"架盾 · 抵挡下一击"))
    if not result:
        result.append((hand[0],None,"弃掉一张"+hand[0]))
    return result


def instruction(r):
    hand="、".join(r["hands"][r["queue"][0]])
    state="；".join(f"{n+1}号体力{r['hp'][n]}"+("有盾" if r["blocked"][n] else "") for n in r["alive"])
    moves="；".join(f"{k}={m[2]}" for k,m in enumerate(options(r),1))
    return f"{RULES} 当前{state}。你的手牌：{hand}。可选行动编号：{moves}。"


def play(r,number,add,finish):
    move,target,label=options(r)[number-1]
    i=r["queue"].pop(0)
    r["hands"][i].remove(move)
    if target is None:
        label="弃置一张手牌"
    elif move==STRIKE:
        r.setdefault("conflicts",[]).append([i,target])
        if r["blocked"][target]:
            r["blocked"][target]=False
            label+="，被盾挡下"
        else:
            r["hp"][target]-=1
            r["damage"][i]+=1
            label+=f"，剩余 {r['hp'][target]} 点体力"
            if r["hp"][target]==0:
                r["alive"].remove(target)
                if target in r["queue"]:
                    r["queue"].remove(target)
                label+="，出局"
    elif move==HEAL:
        r["hp"][i]+=1
    else:
        r["blocked"][i]=True
    add(r,i,label)
    if len(r["alive"])==1 or (not r["queue"] and r["turn"]>=ROUNDS):
        def score(n):
            return r["hp"][n],r["damage"][n]
        top=max(map(score,r["alive"]))
        r["winners"]=[n for n in r["alive"] if score(n)==top]
        winners="、".join(r["seats"][n]["name"] for n in r["winners"])
        finish(r,winners+(" 获胜" if len(r["winners"])==1 else " 并列获胜"))
        return
    if not r["queue"]:
        r["turn"]+=1
        r["queue"]=[n for n in r["first_order"] if n in r["alive"]]
    draw(r)
