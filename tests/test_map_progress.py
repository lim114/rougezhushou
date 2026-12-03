"""Only a qualified current map may publish before the inventory matcher."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import numpy as np

from rouge.vision.recognition import ScreenReader
from tests.acceptance.player_map_acceptance import fixtures


class MapProgressTests(unittest.TestCase):
    def test_qualified_map_precedes_icons_with_unchanged_final_observation(self):
        image=np.full((600,1000,3),80,np.uint8)
        viewport={'source_size':[1000,600],'content_rect':[0,0,1000,600],
                  'analysis_size':[1000,600],'scale':1.,'coordinate_space':'source_frame_normalized'}
        graph=deepcopy(fixtures()[0][0]);graph['status']='matched'
        names=['收藏品','目标生命值','指挥等级','零件箱','未知的凶戾','作战','未知的诡秘']
        raw=[([[10+i*100,10],[80+i*100,10],[80+i*100,30],[10+i*100,30]],name,.99)
             for i,name in enumerate(names)]
        config={'difficulty':{'value':5}}
        for mode in ('matched','recovered','insufficient','shop','expanded'):
            with self.subTest(mode=mode):
                progress=[];order=[];reader=ScreenReader()
                current=deepcopy(graph);current['status']='insufficient' if mode in ('recovered','insufficient') else 'matched'
                rows=raw+([([[10,40],[80,40],[80,60],[10,60]],'收起',.99)] if mode=='expanded' else [])
                def retry(image,texts,nodes,engine):
                    order.append('retry')
                    return texts+[dict(texts[-1])]
                def locate(image,texts,nodes,run):
                    recovered=mode=='recovered' and len(texts)>len(rows)
                    return deepcopy(graph if recovered else current)
                def icons(*args,**kwargs):order.append('icons');return []
                def publish(observation):order.append('map');progress.append(observation)
                with patch('rouge.vision.recognition.read_operator',return_value=None), \
                     patch('rouge.vision.recognition.read_module_page',return_value=None), \
                     patch('rouge.vision.player_shop_hover.shop_snapshot',return_value={'items':[]} if mode=='shop' else None), \
                     patch('rouge.vision.recognition.read_node_content',return_value=None), \
                     patch('rouge.vision.recognition.read_map',side_effect=locate), \
                     patch('rouge.vision.recognition.refine_map_texts',side_effect=retry), \
                     patch('rouge.vision.run_recognition.read_config',return_value=config), \
                     patch('rouge.vision.run_recognition.read_resources',return_value={'life':{'value':3}}), \
                     patch('rouge.vision.run_recognition.near_number',return_value=3), \
                     patch('rouge.vision.run_recognition.match_held_icons',side_effect=icons):
                    expected=reader._interpret(image,viewport,rows,lambda name:None,{})
                    order.clear()
                    actual=reader._interpret(image,viewport,rows,lambda name:None,{},on_map=publish,on_hud=lambda hud:order.append('hud'))
                expected.pop('observed_at');actual.pop('observed_at')
                self.assertEqual(actual,expected)
                if mode in ('matched','recovered'):
                    self.assertEqual([x for x in order if x!='hud'],['retry','map','icons'] if mode=='recovered' else ['map','icons'])
                    if mode=='recovered':self.assertLess(order.index('hud'),order.index('retry'))
                    self.assertEqual(progress[0]['map'],actual['map'])
                    self.assertEqual(progress[0]['map_config'],actual['run']['config'])
                    self.assertIsNone(progress[0]['run'])
                    self.assertIsNot(progress[0]['map'],actual['map'])
                else:self.assertFalse(progress)


if __name__=='__main__':unittest.main()
