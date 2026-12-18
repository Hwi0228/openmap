package org.openstreetmap.josm.plugins.intersectionnamer;
import java.awt.*;import java.awt.event.*;import java.util.*;
import javax.swing.*;
import org.openstreetmap.josm.command.*;
import org.openstreetmap.josm.data.UndoRedoHandler;
import org.openstreetmap.josm.data.osm.*;
import org.openstreetmap.josm.gui.MainApplication;
import org.openstreetmap.josm.plugins.*;
import org.openstreetmap.josm.spi.preferences.Config;
public final class IntersectionNamerPlugin extends Plugin {
 private static final String P="intersectionnamer.",N="청람 교차로\\n은하 교차로\\n별빛 교차로\\n서리 교차로\\n해오름 교차로",A="청람\\n은하\\n별빛\\n서리\\n해오름\\n푸른\\n은빛",B="마루\\n나루\\n뜰\\n고개\\n광장\\n길목\\n언덕";
 public IntersectionNamerPlugin(PluginInformation i){super(i);MainApplication.getMenu().dataMenu.add(new AbstractAction("교차로 이름 자동 생성"){public void actionPerformed(ActionEvent e){runDialog();}});}
 private static java.util.List<String> lines(String s){Set<String> v=new LinkedHashSet<>();for(String x:s.split("\\R")){x=x.trim();if(!x.isEmpty())v.add(x);}return new ArrayList<>(v);}
 private static String load(String k,String d){java.util.List<String> v=Config.getPref().getList(P+k,Collections.emptyList());return v.isEmpty()?d:String.join("\\n",v);}
 private static void save(String k,String s){Config.getPref().putList(P+k,lines(s));}
 private void runDialog(){DataSet ds=MainApplication.getLayerManager().getEditDataSet();if(ds==null){JOptionPane.showMessageDialog(MainApplication.getMainFrame(),"편집 가능한 데이터 레이어가 없습니다.");return;}
  JComboBox<String> mode=new JComboBox<>(new String[]{"목록에서 무작위 추출","앞글자 DB + 뒷글자 DB 조합"});
  JTextArea names=new JTextArea(load("names",N),7,25),pre=new JTextArea(load("prefixes",A),6,18),suf=new JTextArea(load("suffixes",B),6,18);
  JPanel p=new JPanel(new BorderLayout(6,6)),head=new JPanel(new FlowLayout(0));head.add(new JLabel("생성 방식"));head.add(mode);p.add(head,BorderLayout.NORTH);
  JPanel grids=new JPanel(new GridLayout(1,2,6,0)),l=new JPanel(new BorderLayout()),r=new JPanel(new GridLayout(2,1,0,6));
  l.add(new JLabel("전체 이름 목록 (한 줄에 하나)"),BorderLayout.NORTH);l.add(new JScrollPane(names));
  JPanel rp=new JPanel(new BorderLayout()),rs=new JPanel(new BorderLayout());rp.add(new JLabel("앞글자 DB"),BorderLayout.NORTH);rp.add(new JScrollPane(pre));rs.add(new JLabel("뒷글자 DB"),BorderLayout.NORTH);rs.add(new JScrollPane(suf));
  r.add(rp);r.add(rs);grids.add(l);grids.add(r);p.add(grids);
  if(JOptionPane.showConfirmDialog(MainApplication.getMainFrame(),p,"교차로 이름 자동 생성",JOptionPane.OK_CANCEL_OPTION)!=JOptionPane.OK_OPTION)return;
  save("names",names.getText());save("prefixes",pre.getText());save("suffixes",suf.getText());assign(ds,mode.getSelectedIndex(),lines(names.getText()),lines(pre.getText()),lines(suf.getText()));
 }
 private static void assign(DataSet ds,int mode,java.util.List<String> names,java.util.List<String> pre,java.util.List<String> suf){
  Map<Node,Set<Long>> adj=new HashMap<>();for(Way w:ds.getWays()){if(!w.hasKey("highway")||w.isDeleted()||w.isIncomplete())continue;java.util.List<Node> ns=w.getNodes();for(int i=0;i<ns.size();i++){Set<Long>a=adj.computeIfAbsent(ns.get(i),k->new HashSet<>());if(i>0)a.add(ns.get(i-1).getUniqueId());if(i+1<ns.size())a.add(ns.get(i+1).getUniqueId());}}
  java.util.List<Node> targets=new ArrayList<>();for(var e:adj.entrySet()){Node n=e.getKey();if(!n.isDeleted()&&!n.isIncomplete()&&e.getValue().size()>=3&&(!n.hasKey("name")||!"yes".equals(n.get("junction"))))targets.add(n);}
  targets.sort(Comparator.comparingLong(Node::getUniqueId));if(targets.isEmpty()){JOptionPane.showMessageDialog(MainApplication.getMainFrame(),"이름 및 junction 태그를 추가할 교차로를 찾지 못했습니다.");return;}
  Set<String> used=new HashSet<>();for(OsmPrimitive o:ds.allPrimitives()){String n=o.get("name");if(n!=null&&!n.isBlank())used.add(n.trim());}
  Set<String> pool=new LinkedHashSet<>();if(mode==0)pool.addAll(names);else for(String a:pre)for(String b:suf)pool.add(a+b+" 교차로");
  java.util.List<String> c=new ArrayList<>(pool);c.removeIf(x->x.isBlank()||used.contains(x));Collections.shuffle(c);
  java.util.List<Command> cmds=new ArrayList<>();int named=0,tagged=0;
  for(Node original:targets){Node updated=new Node(original);boolean changed=false;
   if(!"yes".equals(original.get("junction"))){updated.put("junction","yes");tagged++;changed=true;}
   if(!original.hasKey("name")&&named<c.size()){updated.put("name",c.get(named++));changed=true;}
   if(changed)cmds.add(new ChangeCommand(original,updated));
  }
  if(cmds.isEmpty()){JOptionPane.showMessageDialog(MainApplication.getMainFrame(),"변경할 교차로가 없습니다.");return;}
  UndoRedoHandler.getInstance().add(new SequenceCommand("교차로 이름 및 junction 태그 추가",cmds));
  int unnamed=0;for(Node n:targets)if(!n.hasKey("name"))unnamed++;
  JOptionPane.showMessageDialog(MainApplication.getMainFrame(),tagged+"개 교차로에 junction=yes를 추가했습니다.\\n"+named+"개 교차로에 이름을 부여했습니다.\\n"+Math.max(0,unnamed-named)+"개는 이름 부족으로 건너뛰었습니다.\\nCtrl+Z로 되돌릴 수 있습니다.");
 }
}
