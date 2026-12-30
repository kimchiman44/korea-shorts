"""Exercise the original roster offline. No requests or audio generation."""
from collections import Counter
import unittest
from unittest.mock import patch

import requests
from studio.base import validate
from . import channel, desk, feeds, heritage, markets, scripts, redub_sources as rs
from .heritage import Skip


def source_rows(kind):
    return [r for r in rs._ROSTER['reservations'] if r['topic'] and rs._resolve(r)[0] == kind]


def sample_photos(topic, positions, key=None):
    rows = []
    for i in positions:
        row = dict(role=topic, id=i, sha1=f'{i:040x}', sha256=f'{i:064x}',
                   attribution='Fixture', license='CC BY 4.0', provider='commons',
                   license_url='https://creativecommons.org/licenses/by/4.0/',
                   original=f'https://upload.wikimedia.org/wikipedia/commons/{i}.jpg',
                   page=f'https://commons.wikimedia.org/?curid={i}')
        if key:
            image = f'https://www.khs.go.kr/unisearch/images/{i}.jpg'
            row.update(id=f'k{key}_{i}', position=i, code='A', license='KOGL Type 1',
                       license_url=heritage.LICENCE, original=image, page=image)
        rows.append(row)
    return rows


def sample_record(row):
    key = row['ccbaCpno']
    return dict(row, key=key, ccmaName='명승' if row['ccbaKdcd']=='15' else '사적',
                content=scripts.FEATURES[key][2].replace('|', ' '), url='fixture', page='fixture')


def sample_desk(card):
    # Run the actual Korean script parser, without contacting a source.
    facts = ([dict(f, status='matched', checked='fixture') for f in card['sources']]
             if 'sources' in card else desk.check_sources(card))
    return desk.build_story(card, facts), sample_photos(card['topic'], range(8))


class Recovery(unittest.TestCase):
    def setUp(self):
        network = patch.object(requests.Session, 'request', side_effect=AssertionError('offline only'))
        network.start()
        self.addCleanup(network.stop)

    def test_whole_roster_and_no_slot_only_matches(self):
        rows = rs._ROSTER['reservations']
        self.assertEqual(Counter(rs.source_kind(r) for r in rows if r['topic']),
                         {'static':10, 'revalidated':7})
        for row in rows:
            if not row['topic']:
                with self.assertRaises(Skip):
                    rs.prepare(row)
        source = source_rows('story')[0]
        for key, value in [('slot',''), ('topic',None), ('key',''), ('title',''), ('captions',0)]:
            with self.assertRaises(Skip):
                rs.prepare(dict(source, **{key:value}))

    def test_all_original_scripts_and_pronunciations(self):
        def photos(info, preferred, _):
            return sample_photos(info['ccbaMnm1'], preferred, info['key'])
        with patch.object(heritage,'record',sample_record), patch.object(heritage,'photos',photos), \
             patch.object(desk,'prepare',sample_desk):
            counts = []
            alternate = 0
            for row in source_rows('heritage') + source_rows('story'):
                ep, assets = rs.prepare(row)
                validate(ep)
                self.assertEqual(ep['redub_source'], 'static')
                self.assertEqual(channel.fingerprint(ep['topic']),row['topic'])
                self.assertEqual(channel.fingerprint(ep['title']),row['title'])
                self.assertGreaterEqual(len(assets),7)
                counts.append(len(ep['beats']))
                kind, card = rs._resolve(row)
                if kind=='story':
                    alternate += card['title'] != ep['title']
        self.assertEqual((len(counts),sum(counts),alternate),(10,183,1))

    def test_unchanged_headline_cannot_mask_different_spoken_text(self):
        row = source_rows('story')[0]
        ep, media = sample_desk(rs._resolve(row)[1])
        ep['beats'][2][1] = '새로운 원고입니다.'
        with patch.object(desk,'prepare',return_value=(ep,media)), self.assertRaises(Skip):
            rs.prepare(row)

    def test_missing_directed_photo_and_rights_block_recovery(self):
        row = source_rows('heritage')[0]
        info = sample_record(rs._resolve(row)[1])
        positions = scripts.FEATURES[info['key']][4]
        assets = sample_photos(info['ccbaMnm1'], positions, info['key'])
        with patch.object(heritage,'record',return_value=info):
            for bad in (assets[1:], [dict(assets[0],code='B'),*assets[1:]]):
                with patch.object(heritage,'photos',return_value=bad), self.assertRaises(Skip):
                    rs.prepare(row)

    def test_incomplete_evidence_and_duplicate_media_block_recovery(self):
        row = source_rows('story')[0]
        ep, media = sample_desk(rs._resolve(row)[1])
        for bad in ([dict(media[0],license='CC BY-NC 4.0'),*media[1:]], [media[1],*media[1:]]):
            with patch.object(desk,'prepare',return_value=(ep,bad)), self.assertRaises(Skip):
                rs.prepare(row)
        ep['sources'][0]['status']='unavailable'
        with patch.object(desk,'prepare',return_value=(ep,media)), self.assertRaises(Skip):
            rs.prepare(row)

    def test_no_fallback_when_original_live_series_fails(self):
        for kind, module, method in [('wdi',feeds,'chart'), ('sport',feeds,'sport'),
                                     ('imports',markets,'report')]:
            for row in source_rows(kind):
                with patch.object(module,method,side_effect=Skip('no data')), \
                     patch.object(desk,'prepare',side_effect=AssertionError), self.assertRaises(Skip):
                    rs.prepare(row)

    def test_live_comparison_must_keep_original_title_topic_and_horizon(self):
        # A synthetic fixture title avoids storing actual reservation metadata here.
        row = source_rows('wdi')[0]
        card = rs._resolve(row)[1]
        fact = dict(name='통계', terms=['KOR'], status='matched', checked='fixture', body_sha256='a'*64)
        def chart(year):
            with patch.object(feeds,'series',return_value=(2000,year,10,20,dict(fact))):
                return feeds.chart(card)
        original = chart(rs._LAST_YEAR)
        fixture = dict(row,title=channel.fingerprint(original['title']))
        with patch.dict(rs._ROSTER,reservations=[fixture]), patch.object(desk,'prepare',sample_desk):
            with patch.object(feeds,'chart',return_value=original):
                ep,_=rs.prepare(fixture)
                self.assertEqual(ep['redub_source'],'revalidated')
            for bad in (chart(rs._LAST_YEAR+1), dict(original,title='다른 제목'),
                        dict(original,topic='다른 주제'), dict(original,facts=[])):
                with patch.object(feeds,'chart',return_value=bad),self.assertRaises(Skip):
                    rs.prepare(fixture)
