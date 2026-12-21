"""Public job leads. Python 3.11+, standard library only."""
import json
import re
import time
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urlunsplit, parse_qsl, urlencode
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
SITES = {
    'kofia': 'https://www.kofia.or.kr/brd/m_96/list.do',
    'kvca': 'https://www.kvca.or.kr/Program/user_board/list.html?a_cd=7&a_gb=board&a_item=0&sm=3_2',
    'kubs': 'https://biz.korea.ac.kr/cdc/recruitment/recruitment.html',
    'telegram': 'https://t.me/s/KrFinJobPostings',
}
for token in ('fusionworldwide','casetify','coupang','tenstorrent'):
    SITES[token] = f'https://boards-api.greenhouse.io/v1/boards/{token}/jobs'


def clean(link):
    try:
        p = urlsplit(link)
        if p.scheme not in ('https','http') or not p.hostname or p.username is not None:
            return None
        if p.port not in (None,80,443) or re.search(r'[\s\\]', p.netloc):
            return None
    except ValueError:
        return None
    path = p.path
    keys = {'kofia.or.kr':'seq','kvca.or.kr':'po_no','biz.korea.ac.kr':'no',
            'saramin.co.kr':'rec_idx'}
    host = p.hostname.removeprefix('www.')
    keep = keys.get(host)
    pairs = [(k,v) for k,v in parse_qsl(p.query)
             if not re.match('utm_|token|email|password|signature|session|gh_src|access_token|fbclid',k,re.I)]
    if keep and any(k==keep for k,v in pairs):
        fields={keep}
        if host=='kvca.or.kr':
            fields.update(('a_cd','a_gb','a_item','sm','type'))
        pairs = [(k,v) for k,v in pairs if k in fields]
    if host.endswith('linkedin.com') and '/jobs/view/' in path:
        match = re.search(r'(\d{7,})/?$',path)
        if match:
            return 'https://www.linkedin.com/jobs/view/'+match[1]+'/'
    return urlunsplit((p.scheme,p.hostname,path,urlencode(sorted(pairs)),''))


def day(stamp):
    if not stamp:
        return None
    try:
        dt = datetime.fromisoformat(stamp)
        return (dt.astimezone(KST) if dt.tzinfo else dt).date().isoformat()
    except ValueError:
        return None


def dates(text):
    return [d for s in re.findall(r'20\d\d[./-]\d\d[./-]\d\d',text)
            if (d:=day(re.sub(r'[./]','-',s)))]


def lead(source,url,title,posted=None,deadline=None,signal=None):
    return dict(source=source,url=clean(url),title=' '.join(title.split())[:180],
                posted=posted,deadline=deadline,signal=signal)


class Listing(HTMLParser):
    """Track table rows, anchor text and Telegram message blocks."""
    def __init__(self):
        super().__init__()
        self.links = []
        self.row = []
        self.anchor = None
        self.post = None
        self.depth = 0
        self.body = None

    def handle_starttag(self,tag,attrs):
        a = dict(attrs)
        if tag in ('tr','li'):
            self.row = []
        if tag=='div':
            self.depth += 1
            if 'data-post' in a:
                self.post = {'id': a['data-post'], 'depth': self.depth}
            if 'tgme_widget_message_text' in a.get('class','').split():
                self.body = self.depth
        if tag=='time' and self.post:
            self.post['time'] = day(a.get('datetime'))
        if tag=='a' and a.get('onclick') and a.get('href','').lower() in ('','#','javascript:void(0);','javascript:;'):
            a['href']='javascript:'+a['onclick']
        if tag=='a' and a.get('href'):
            self.anchor = (a['href'],[],self.row,self.post if self.body else None)
        if tag=='br':
            self.handle_data(' ')

    def handle_data(self,s):
        self.row.append(s)
        if self.anchor:
            self.anchor[1].append(s)

    def handle_endtag(self,tag):
        if tag in ('tr','li'):
            self.row = []
        if tag=='div':
            if self.body==self.depth:
                self.body=None
            if self.post and self.post['depth']==self.depth:
                self.post=None
            self.depth -= 1
        if tag=='a' and self.anchor:
            self.links.append(self.anchor)
            self.anchor=None


def anchors(html):
    parser=Listing()
    parser.feed(html)
    return parser.links


def board(source,html):
    out=[]
    for href,parts,row,_ in anchors(html):
        title=' '.join(''.join(parts).split())
        if not title:
            continue
        if source=='kofia':
            js=re.search(r"""(?:fn\w*|go\w*|view\w*)\s*\(\s*['"]?(\d{4,})""",href,re.I)
            if js and 'javascript:' in href.lower():
                href='view.do?seq='+js[1]
            if 'view.do?' not in href or 'seq=' not in href:
                continue
            seq=dict(parse_qsl(urlsplit(href).query)).get('seq','')
            if not seq.isdigit():
                continue
            href='view.do?seq='+seq
        if source=='kvca' and ('listbody' not in href or 'po_no=' not in href):
            continue
        if source=='kubs' and 'recruitment_view' not in href:
            continue
        detail = title if source=='kubs' else ' '.join(row)
        ds=dates(detail)
        close=dates(detail.split('채용마감일')[-1]) if '채용마감일' in detail else []
        posted=ds[-1] if len(ds)>bool(close) else None
        if re.search(r'채용마감 여부\s*:\s*마감',detail):
            continue
        out.append(lead(source,urljoin(SITES[source],href),title.split('모집부문')[0],
                        posted,close[0] if close else None))
    return [x for x in out if x['url']]


def telegram(html):
    out=[]
    for href,parts,_,post in anchors(html):
        if not post or not post['id'].startswith('KrFinJobPostings/'):
            continue
        u=clean(href)
        if u and urlsplit(u).hostname not in ('t.me','telegram.me'):
            item=lead('telegram',u,''.join(parts),signal=post.get('time'))
            item['message']=post['id']
            out.append(item)
    return out


def company(source,raw):
    rows=json.loads(raw)['jobs']
    if not rows:
        raise ValueError('no jobs')
    return [lead(source,r['absolute_url'],r['title']+' · '+r['location']['name'],
                 day(r.get('first_published')),signal=day(r.get('updated_at')))
            for r in rows if re.search('Korea|Seoul|Pangyo|Suwon|한국|서울',r['location']['name'],re.I)]


def fetch(url):
    req=Request(url,headers={'User-Agent':'PublicJobDigest/1.0 (scheduled daily)'})
    with urlopen(req,timeout=18) as response:
        raw=response.read(5_000_001)
        if len(raw)>5_000_000:
            raise ValueError('oversize')
        for encoding in ('utf-8-sig',response.headers.get_content_charset(),'cp949'):
            if encoding:
                try:
                    return raw.decode(encoding)
                except (UnicodeError,LookupError):
                    pass
        raise ValueError('encoding')


KOFIA_MOBILE='https://m.kofia.or.kr/brd/m_33/list.do'


def kofia_page(get,url,stats):
    from urllib.error import URLError, HTTPError
    stats.setdefault('route','desktop')
    if stats['route']=='desktop':
        try:
            rows=board('kofia',get(url))
            if rows:
                return rows
            stats['primary_error']='NoListingLinks'
        except HTTPError as exc:
            if exc.code<500:
                raise
            stats['primary_error']='HTTP'+str(exc.code)
        except (URLError,TimeoutError,ConnectionError) as exc:
            stats['primary_error']=type(getattr(exc,'reason',exc)).__name__
        stats['route']='mobile'
    return board('kofia',get(url.replace(SITES['kofia'],KOFIA_MOBILE,1)))


def collect(get,today):
    items,report=[],{}
    cutoff=(today-timedelta(days=2)).isoformat()
    for source,base in SITES.items():
        url=base
        stats=report[source]={'pages':0,'links':0,'state':'ok'}
        seen=set()
        try:
            for i in range(4):
                if i:
                    time.sleep(1)
                if source=='kofia':
                    rows=kofia_page(get,url,stats)
                elif source=='telegram':
                    rows=telegram(get(url))
                elif 'greenhouse.io' in base:
                    rows=company(source,get(url))
                else:
                    rows=board(source,get(url))
                if not rows and 'greenhouse.io' not in base:
                    raise ValueError('no listing links')
                ids={r['url'] for r in rows}
                if i and ids<=seen:
                    stats['state']='repeated_page'
                    break
                seen.update(ids)
                items.extend(rows)
                stats.update(pages=i+1,links=len(seen))
                if 'greenhouse.io' in base:
                    break
                stamps=[r['posted'] or r['signal'] for r in rows]
                if all(stamps) and max(stamps)<cutoff:
                    break
                if source=='telegram':
                    before=min(int(r['message'].split('/')[-1]) for r in rows)
                    url=base+'?before='+str(before)
                else:
                    url=base+('&' if '?' in base else '?')+'page='+str(i+2)
            else:
                stats['state']='page_limit'
        except Exception as exc:
            stats['state']=type(exc).__name__+str(getattr(exc,'code',''))
            reason=getattr(exc,'reason',None)
            if isinstance(reason, Exception):
                stats['reason']=type(reason).__name__
    if 'kofia' in report:
        report['kofia']['telegram_recent_links']=len({
            r['url'] for r in items if r['source']=='telegram'
            and (r.get('signal') or '')>=cutoff
            and r['url'].startswith('https://www.kofia.or.kr/brd/m_96/view.do?')
        })
    return items,report


def identity(key):
    part=urlsplit(key)
    if part.hostname in ('www.kvca.or.kr','kvca.or.kr'):
        number=dict(parse_qsl(part.query)).get('po_no')
        if number and number.isdigit():
            return urlunsplit((part.scheme,part.netloc,part.path,'po_no='+number,''))
    return key


def merge(log, items, today):
    for prior in list(log):
        key=identity(prior)
        if key!=prior:
            row=log.pop(prior)
            other=log.get(key,row)
            log[key]={**other,**row,'first':min(row['first'],other['first']),
                      'last':max(row['last'],other['last']),
                      'sources':sorted(set(row['sources']+other['sources']))}

    low=(today-timedelta(days=2)).isoformat()
    high=today.isoformat()
    for r in items:
        key=r['url']
        if not key:
            continue
        key=identity(key)
        old=log.get(key,{})
        if len(old.get('url',''))>len(r['url']):
            r=dict(r,url=old['url'])
        entry={**old,**{k:v for k,v in r.items() if v},'last':high,
               'first':old.get('first',high),
               'sources':sorted(set(old.get('sources',[]))|{r['source']})}
        if old.get('posted'):
            entry['posted']=old['posted']
        if old.get('deadline') and r.get('deadline') and old['deadline']!=r['deadline']:
            entry['previous_deadline']=old['deadline']
        log[key]=entry
    active=[]
    for entry in log.values():
        d=entry.get('posted') or entry.get('signal') or entry['first']
        if low<=d<=high and (entry.get('deadline') or high)>=high:
            active.append(dict(entry,status='listed' if entry.get('posted') else 'verify'))
    return sorted(active,key=lambda r:(r['status'],r.get('deadline','9999'),r['url']))


def run(folder,get=fetch,now=None):
    now=now or datetime.now(KST)
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/'history.json'
    log=json.loads(path.read_text('utf8')) if path.exists() else {}
    rows,report=collect(get,now.date())
    latest=merge(log,rows,now.date())
    summary={'generated':now.isoformat(),'sources':report,'count':len(latest)}
    for name,data in [('history',log),('latest',{**summary,'jobs':latest}),('status',summary)]:
        temp=folder/(name+'.tmp')
        temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n','utf8')
        temp.replace(folder/(name+'.json'))
    print(json.dumps(summary))
    return bool(rows)


if __name__=='__main__':
    raise SystemExit(0 if run(Path('data')) else 1)
