package org.openstreetmap.josm.plugins.residentialareagenerator;
import java.awt.event.ActionEvent;
import javax.swing.*;
import org.openstreetmap.josm.command.SequenceCommand;
import org.openstreetmap.josm.data.UndoRedoHandler;
import org.openstreetmap.josm.data.osm.*;
import org.openstreetmap.josm.gui.MainApplication;
import org.openstreetmap.josm.gui.layer.OsmDataLayer;
public final class GenerateResidentialAreaAction extends AbstractAction {
 private static final long serialVersionUID=1L;
 public GenerateResidentialAreaAction(){super("주거단지 설계 생성기");}
 public void actionPerformed(ActionEvent e){
  OsmDataLayer layer=MainApplication.getLayerManager().getEditLayer();
  if(layer==null){warn("편집 레이어가 없습니다.");return;}
  DataSet ds=layer.getDataSet(); Way boundary=null; int count=0;
  for(OsmPrimitive p:ds.getSelected()) if(p instanceof Way w && w.isClosed() && w.getNodesCount()>=4){boundary=w;count++;}
  if(count!=1){warn("부지 경계로 사용할 폐합 Way 하나만 선택하세요.");return;}
  JComboBox<PlanType> type=new JComboBox<>(PlanType.values());
  JSpinner road=new JSpinner(new SpinnerNumberModel(7,4,16,1));
  JSpinner seed=new JSpinner(new SpinnerNumberModel(42,0,999999,1));
  JCheckBox existing=new JCheckBox("기존 건물·도로와 충돌 회피",true);
  JPanel p=new JPanel(new java.awt.GridLayout(0,2,8,6));
  p.add(new JLabel("개발 유형"));p.add(type);p.add(new JLabel("도로 폭(m)"));p.add(road);
  p.add(new JLabel("배치 Seed"));p.add(seed);p.add(existing);
  if(JOptionPane.showConfirmDialog(MainApplication.getMainFrame(),p,"주거단지 설계",JOptionPane.OK_CANCEL_OPTION)!=JOptionPane.OK_OPTION)return;
  MasterPlanGenerator.Result r;
  try {r=MasterPlanGenerator.generate(boundary,(PlanType)type.getSelectedItem(),(int)road.getValue(),(int)seed.getValue(),ds,existing.isSelected());}
  catch(RuntimeException ex){warn("계획 생성 실패: "+ex.getMessage());return;}
  if(r.commands.isEmpty()){warn("배치 가능한 공간을 찾지 못했습니다. 부지 크기와 경계를 확인하세요.");return;}
  String msg="설계안 미리보기\n\n주거동: "+r.buildings+"개\n도로: "+r.roads+"개\n보행로: "+r.paths+"개\n주차장: "+r.parking+"개\n녹지·공개공지: "+r.green+"개\n놀이터: "+r.playgrounds+"개\n\n실제 현황을 나타내는 데이터가 아닌 계획 초안입니다. 충돌과 도로 연결을 확인하세요.";
  if(JOptionPane.showConfirmDialog(MainApplication.getMainFrame(),msg,"설계안 적용",JOptionPane.OK_CANCEL_OPTION,JOptionPane.INFORMATION_MESSAGE)!=JOptionPane.OK_OPTION)return;
  UndoRedoHandler.getInstance().add(new SequenceCommand("주거단지 설계 생성",r.commands));
  ds.setSelected(r.created);
 }
 private static void warn(String s){JOptionPane.showMessageDialog(MainApplication.getMainFrame(),s,"주거단지 설계 생성기",JOptionPane.WARNING_MESSAGE);}
}