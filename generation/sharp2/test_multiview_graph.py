import unittest
from multiview_graph import build_graph


def edge(a,b,inliers=120,ratio=.82,cov=.20,err=.4):
    return {'a':a,'b':b,'report_data':{'accepted':True,'inliers':inliers,'inlier_ratio':ratio,'candidate_coverage':cov,'median_sampson_px':err}}


class GraphTests(unittest.TestCase):
    def test_three_views_never_auto_ba(self):
        images=['a.png','b.png','c.png']
        g=build_graph(images,[edge(0,1),edge(1,2),edge(2,0)])
        self.assertTrue(g['connected']);self.assertEqual(g['cycle_rank'],1)
        self.assertFalse(g['ba_recommendation']['enabled'])
        self.assertEqual(g['ba_recommendation']['reason'],'too_few_views')

    def test_four_view_cycle_enables_refine_only(self):
        images=['a.png','b.png','c.png','d.png']
        g=build_graph(images,[edge(0,1),edge(1,2),edge(2,3),edge(3,0)])
        self.assertTrue(g['connected']);self.assertEqual(g['cycle_rank'],1)
        self.assertTrue(g['ba_recommendation']['enabled'])
        self.assertEqual(g['ba_recommendation']['mode'],'pycolmap_refine_only')

    def test_star_graph_is_not_redundant_enough(self):
        images=['a.png','b.png','c.png','d.png']
        g=build_graph(images,[edge(0,1),edge(0,2),edge(0,3)])
        self.assertTrue(g['connected']);self.assertEqual(g['cycle_rank'],0)
        self.assertFalse(g['ba_recommendation']['enabled'])
        self.assertEqual(g['ba_recommendation']['reason'],'no_constraint_cycle')

if __name__=='__main__':unittest.main()

class SplatRegGraphTests(unittest.TestCase):
    def test_splatreg_not_run_does_not_change_roma_acceptance(self):
        images=['a.png','b.png','c.png','d.png']
        g=build_graph(images,[edge(0,1),edge(1,2),edge(2,3),edge(3,0)])
        self.assertEqual(g['accepted_edge_count'],4)
        self.assertTrue(all(x['splatreg_status']=='not_run' for x in g['accepted_edges']))

    def test_splatreg_rejection_vetoes_only_that_edge(self):
        images=['a.png','b.png','c.png','d.png']
        e=edge(0,1);e['splatreg_report_data']={'accepted':False,'guard':{'reasons':['splatreg_ambiguous']}}
        g=build_graph(images,[e,edge(1,2),edge(2,3),edge(3,0),edge(0,2)])
        self.assertTrue(any(x.get('reason')=='splatreg_guard_rejected' for x in g['rejected_edges']))
        self.assertFalse(any(x['a_index']==0 and x['b_index']==1 for x in g['accepted_edges']))

    def test_splatreg_acceptance_is_corroboration_not_replacement(self):
        images=['a.png','b.png','c.png','d.png']
        e=edge(0,1);e['splatreg_report_data']={'accepted':True,'guard':{'heldout_median_relative_gain':.2,'delta_rotation_deg':.2,'delta_translation_fraction_of_target_extent':.002,'covariance':{'available':True}}}
        g=build_graph(images,[e,edge(1,2),edge(2,3),edge(3,0)])
        hit=[x for x in g['accepted_edges'] if x['a_index']==0 and x['b_index']==1][0]
        self.assertEqual(hit['splatreg_status'],'accepted')
        self.assertGreater(hit['splatreg_quality'],0.5)
